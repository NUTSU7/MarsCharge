"""Drives one settlement's plant on a fixed time step with one of the controllers."""
import logging
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from app import config
from app.energy.forecast import make_forecast, solar_now
from app.energy.metrics import Metrics
from app.energy.model import MET_TOLERANCE_KWH, DispatchPlan, EnergyState, Flows, apply_dispatch
from app.energy.naive import NaiveController
from app.energy.optimizer import OptimizedController
from app.game.storms import StormSystem

log = logging.getLogger("marscharge.energy")
SOLVE_BUDGET_MS = 20.0

CONTROLLERS = {"naive": NaiveController, "optimized": OptimizedController}
STEPS_PER_HOUR = round(1.0 / config.SIM_STEP_H)
SAMPLE_STEPS = round(config.HISTORY_SAMPLE_H / config.SIM_STEP_H)
HISTORY_KEYS = ("solar", "gen", "discharge", "charge", "load", "soc")


@dataclass
class StepResult:
    flows: Flows
    met: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)


class EnergyRunner:
    def __init__(self, state: EnergyState, lat: float, lon: float, weather: StormSystem,
                 origin_h: float, controller: str = "optimized", seed: int = 0,
                 label: str = "settlement"):
        self.label = label
        self.state, self.lat, self.lon, self.weather = state, lat, lon, weather
        self.origin_h = origin_h
        self.steps = 0
        self.rng = np.random.default_rng(seed)
        self.metrics = Metrics(start_soc_kwh=state.soc_kwh, soc_kwh=state.soc_kwh)
        self.plan = DispatchPlan()
        self.flows = Flows()
        self.solve_times_ms: list[float] = []
        self.history: deque = deque(maxlen=round(config.HOURS_PER_SOL / config.HISTORY_SAMPLE_H))
        self._bucket = dict.fromkeys(HISTORY_KEYS, 0.0)
        self._planned_ids: set[str] = set()
        self.set_controller(controller)

    @property
    def t_h(self) -> float:
        return self.origin_h + self.steps * config.SIM_STEP_H

    def set_controller(self, name: str) -> None:
        self.controller = CONTROLLERS[name]()
        self.dirty = True

    def replan(self) -> None:
        t = self.t_h
        forecast = None
        if not self.controller.reactive:
            first = (STEPS_PER_HOUR - self.steps % STEPS_PER_HOUR) * config.SIM_STEP_H
            forecast = make_forecast(self.lat, self.lon, t, first, self.state.solar_peak_kw,
                                     self.weather, config.FORECAST_NOISE, self.rng)
        self.plan = self.controller.dispatch(self.state, t, forecast)
        if not self.controller.reactive:
            self.solve_times_ms.append(self.plan.solve_ms)
            del self.solve_times_ms[:-2000]
            log.log(logging.WARNING if self.plan.solve_ms > SOLVE_BUDGET_MS else logging.DEBUG,
                    "dispatch %s solved in %.1f ms", self.label, self.plan.solve_ms)
        self._planned_ids = {r.id for r in self.state.requests}
        self.dirty = False

    def step(self) -> StepResult:
        t, dt = self.t_h, config.SIM_STEP_H
        new_request = any(r.id not in self._planned_ids for r in self.state.requests)
        if (self.controller.reactive or self.dirty or new_request
                or self.steps % STEPS_PER_HOUR == 0):
            self.replan()
        solar = solar_now(self.lat, self.lon, t + dt / 2, self.state.solar_peak_kw, self.weather)
        flows = apply_dispatch(self.state, self.plan, solar, dt)
        self.flows = flows
        self.metrics.record(flows, self.state.soc_kwh, dt)
        self.steps += 1

        result = StepResult(flows)
        remaining = []
        for r in self.state.requests:
            if r.energy_needed_kwh <= MET_TOLERANCE_KWH:
                result.met.append(r.id)
            elif self.t_h >= r.deadline_h - 1e-6:
                result.missed.append(r.id)
            else:
                remaining.append(r)
        self.state.requests[:] = remaining
        self.metrics.requests_met += len(result.met)
        self.metrics.requests_missed += len(result.missed)
        self._sample(flows)
        return result

    def _sample(self, f: Flows) -> None:
        b = self._bucket
        b["solar"] += f.solar_used_kw
        b["gen"] += f.gen_kw
        b["discharge"] += f.discharge_kw
        b["charge"] += f.charge_kw
        b["load"] += f.load_kw
        if self.steps % SAMPLE_STEPS == 0:
            sample = {k: round(v / SAMPLE_STEPS, 2) for k, v in b.items()}
            sample["soc"] = round(self.state.soc_kwh / self.state.capacity_kwh, 4)
            sample["t_h"] = round(self.t_h, 2)
            self.history.append(sample)
            self._bucket = dict.fromkeys(HISTORY_KEYS, 0.0)
