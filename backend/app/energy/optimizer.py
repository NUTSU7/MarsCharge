"""Rolling-horizon MIP dispatch (OR-Tools pywraplp). Only the first step of each plan is applied."""
import logging
import time

from ortools.linear_solver import pywraplp

from app import config
from app.energy.forecast import Forecast
from app.energy.model import EPS, ChargeRequest, DispatchPlan, EnergyState
from app.energy.naive import NaiveController

log = logging.getLogger("marscharge.optimizer")

DELAY_DISCOUNT = 0.002        # later fuel is slightly cheaper, so the receding horizon defers it
EARLY_CHARGE_BIAS = 0.003     # but vehicles are charged earlier when otherwise indifferent
MAX_INDIVIDUAL_REQUESTS = 12


def warm_up() -> None:
    """The first solve loads the native solver; pay that cost before the game starts."""
    state = EnergyState()
    OptimizedController().dispatch(state, 0.0, Forecast(0.0, [1.0] * config.HORIZON_STEPS,
                                                        [0.0] * config.HORIZON_STEPS))


class OptimizedController:
    name = "optimized"
    reactive = False

    def dispatch(self, state: EnergyState, t_h: float, forecast: Forecast) -> DispatchPlan:
        started = time.perf_counter()
        plan = self._solve(state, t_h, forecast, config.BINARY_STEPS)
        if plan is None:
            # Out of time before any integer solution: the pure LP relaxation is quick.
            log.debug("no integer plan within the time limit, using the LP relaxation")
            plan = self._solve(state, t_h, forecast, 0)
        if plan is None:
            log.warning("solver found no plan, falling back to naive")
            plan = NaiveController().dispatch(state, t_h, forecast)
        plan.solve_ms = (time.perf_counter() - started) * 1000
        log.debug("dispatch solved in %.1f ms", plan.solve_ms)
        return plan

    def _solve(self, state: EnergyState, t_h: float, forecast: Forecast,
               binary_steps: int) -> DispatchPlan | None:
        solver = pywraplp.Solver.CreateSolver(config.SOLVER if binary_steps else "GLOP")
        inf = solver.infinity()
        steps = forecast.step_h
        n = len(steps)
        starts = [sum(steps[:k]) for k in range(n)]
        eta, cap = state.eta, state.capacity_kwh
        soc0 = min(state.soc_kwh, cap)
        sat_max = state.satellites * config.SAT_LOAD_KW
        income_per_kwh = config.SAT_INCOME_PER_HOUR / config.SAT_LOAD_KW
        has_gen = state.has_generator

        # Each request gets its own variables; with a long queue, those due in the same step are
        # planned as one block of energy to keep the model small.
        aggregate = len(state.requests) > MAX_INDIVIDUAL_REQUESTS
        groups: dict[int, list[tuple[ChargeRequest, list[float]]]] = {}
        for index, r in enumerate(state.requests):
            left = r.deadline_h - t_h
            if left <= EPS or r.energy_needed_kwh <= EPS:
                continue
            # Keep the margin only while the vehicle can still be filled in the shorter window.
            early = left - config.CHARGE_DEADLINE_MARGIN_H
            if early * r.max_power_kw >= r.energy_needed_kwh:
                left = early
            frac = [min(1.0, max(0.0, left - starts[k]) / steps[k]) for k in range(n)]
            last = max(k for k in range(n) if frac[k] > EPS)
            groups.setdefault(last if aggregate else index, []).append((r, frac))

        cost = []
        soc, p = [], {g: [] for g in groups}
        prev_on = 1.0 if state.gen_on else 0.0
        previous_soc = soc0
        gen_vars, sat_vars = [], []
        for k, dt in enumerate(steps):
            later = 1.0 - DELAY_DISCOUNT * k
            solar = solver.NumVar(0, forecast.solar_kw[k], f"s{k}")
            gen = solver.NumVar(0, state.gen_max_kw if has_gen else 0, f"g{k}")
            if has_gen and k < binary_steps:
                on = solver.BoolVar(f"u{k}")
            else:
                on = solver.NumVar(0, 1 if has_gen else 0, f"u{k}")
            start = solver.NumVar(0, 1, f"st{k}")
            charge = solver.NumVar(0, state.batt_power_kw, f"c{k}")
            discharge = solver.NumVar(0, state.batt_power_kw, f"d{k}")
            level = solver.NumVar(0, cap, f"soc{k}")
            share = solver.NumVar(0, 1, f"a{k}")
            unmet = solver.NumVar(0, state.base_load_kw, f"un{k}")
            low = solver.NumVar(0, inf, f"low{k}")

            solver.Add(gen <= state.gen_max_kw * on)
            solver.Add(gen >= state.gen_min_kw * on)
            solver.Add(start >= on - prev_on)
            prev_on = on

            ev = []
            for g, members in groups.items():
                limit = sum(r.max_power_kw * frac[k] for r, frac in members)
                var = solver.NumVar(0, limit, f"p{g}_{k}")
                p[g].append(var)
                ev.append(var)
                cost.append(EARLY_CHARGE_BIAS * k * dt * var)
            if ev:
                solver.Add(solver.Sum(ev) <= state.charger_kw)

            solver.Add(solar + gen + discharge + unmet
                       == state.base_load_kw + solver.Sum(ev) + sat_max * share + charge)
            solver.Add(level == previous_soc + charge * (eta * dt) - discharge * (dt / eta))
            solver.Add(low >= config.RESERVE_SOC_FRACTION * cap - level)
            previous_soc = level
            soc.append(level)
            gen_vars.append(gen)
            sat_vars.append(share)

            cost += [
                gen * (dt * config.FUEL_COST_PER_KWH * later),
                start * (config.GEN_START_COST * later),
                charge * (dt * config.WEAR_COST_PER_KWH),
                discharge * (dt * config.WEAR_COST_PER_KWH),
                unmet * (dt * config.UNMET_PENALTY_PER_KWH),
                low * config.RESERVE_PENALTY_PER_KWH,
                share * (-sat_max * dt * (income_per_kwh + config.SAT_UPTIME_BONUS_PER_KWH)),
            ]

        for g, members in groups.items():
            need = sum(r.energy_needed_kwh for r, _ in members)
            miss = solver.NumVar(0, need, f"miss{g}")
            solver.Add(solver.Sum([p[g][k] * steps[k] for k in range(n)]) + miss == need)
            cost.append(miss * config.MISSED_CHARGE_PENALTY_PER_KWH)

        # End the horizon with at least today's charge (soft, so it never makes the model infeasible).
        shortfall = solver.NumVar(0, inf, "short")
        target = min(cap, max(soc0, config.TERMINAL_MIN_SOC_FRACTION * cap))
        solver.Add(soc[-1] + shortfall >= target)
        cost.append(shortfall * config.TERMINAL_SHORTFALL_PENALTY)

        solver.Minimize(solver.Sum(cost))
        params = pywraplp.MPSolverParameters()
        if binary_steps:
            solver.SetTimeLimit(config.SOLVER_TIME_LIMIT_MS)
            params.SetDoubleParam(pywraplp.MPSolverParameters.RELATIVE_MIP_GAP, 0.005)
        status = solver.Solve(params)
        if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
            return None

        charge_kw: dict[str, float] = {}
        for g, members in groups.items():
            energy = max(0.0, p[g][0].solution_value()) * steps[0]
            # Least slack first.
            for r, frac in sorted(members, key=lambda m: (m[0].deadline_h - t_h)
                                  - m[0].energy_needed_kwh / m[0].max_power_kw):
                window = min(steps[0] * frac[0], r.deadline_h - t_h)
                if window <= EPS:
                    continue
                take = min(energy, r.energy_needed_kwh, r.max_power_kw * window)
                if take > 1e-6:
                    charge_kw[r.id] = take / window
                    energy -= take
        gen_kw = gen_vars[0].solution_value()
        return DispatchPlan(gen_kw=gen_kw if gen_kw > 0.5 else 0.0,
                            sat_share=sat_vars[0].solution_value(), charge_kw=charge_kw)
