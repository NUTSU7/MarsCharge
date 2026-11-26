import numpy as np
import pytest

from app import config
from app.energy.model import ChargeRequest, DispatchPlan, EnergyState, apply_dispatch
from app.energy.naive import NaiveController
from app.energy.optimizer import OptimizedController, warm_up
from app.energy.scenario import build_duel, run_headless


@pytest.fixture(scope="module")
def duel():
    warm_up()
    return {name: run_headless(name, seed=42, sols=5) for name in ("naive", "optimized")}


def test_optimizer_beats_naive(duel):
    naive, opt = duel["naive"].metrics, duel["optimized"].metrics
    assert opt.fuel_credits < naive.fuel_credits
    assert opt.equalized_fuel_credits < naive.equalized_fuel_credits
    assert opt.service_pct >= naive.service_pct
    assert opt.unmet_kwh <= naive.unmet_kwh + 1e-6
    # Satellites earn less per kWh than fuel costs, so the optimizer may shed them: judge on profit.
    assert opt.net_credits > naive.net_credits


def test_solve_time(duel):
    times = np.array(duel["optimized"].solve_times_ms)
    assert np.median(times) < 20     # median, so a busy test machine doesn't flake


def test_duel_conditions_are_identical_and_seeded():
    a, b = build_duel(42), build_duel(42)
    assert a.arrivals == b.arrivals and a.storms == b.storms
    assert build_duel(43).arrivals != a.arrivals
    naive, opt = a.make_runner("naive"), a.make_runner("optimized")
    for _ in range(600):
        for runner in (naive, opt):
            a.add_arrivals(runner)
            runner.step()
        assert naive.flows.solar_kw == pytest.approx(opt.flows.solar_kw)


def test_physics_balances_energy():
    state = EnergyState(soc_kwh=100)
    state.requests.append(ChargeRequest("r", 10, 5, 20))
    f = apply_dispatch(state, DispatchPlan(gen_kw=20, charge_kw={"r": 20}), 30.0, 0.5)
    assert f.solar_used_kw + f.gen_kw + f.discharge_kw == pytest.approx(f.load_kw + f.charge_kw)
    assert state.requests[0].energy_needed_kwh == pytest.approx(0)
    assert f.fuel_cost == pytest.approx(20 * 0.5 + config.GEN_START_COST)


def test_shortfall_sheds_satellites_before_base_load():
    state = EnergyState(soc_kwh=0, gen_max_kw=0)
    f = apply_dispatch(state, DispatchPlan(), 6.0, 0.1)
    assert f.base_kw == pytest.approx(config.BASE_LOAD_KW)
    assert f.sat_kw == pytest.approx(1.0)
    assert f.unmet_kw == 0


def test_naive_generator_hysteresis():
    naive, state = NaiveController(), EnergyState(soc_kwh=40)
    assert naive.dispatch(state, 0, None).gen_kw == config.GEN_MAX_KW
    state.soc_kwh, state.gen_on = 100, True
    assert naive.dispatch(state, 0, None).gen_kw == config.GEN_MAX_KW
    state.soc_kwh = 125
    assert naive.dispatch(state, 0, None).gen_kw == 0


def test_optimizer_still_plans_when_the_mip_times_out(monkeypatch):
    runner = build_duel(42).make_runner("optimized")
    original = OptimizedController._solve

    def timed_out(self, state, t_h, forecast, binary_steps):
        return None if binary_steps else original(self, state, t_h, forecast, binary_steps)

    monkeypatch.setattr(OptimizedController, "_solve", timed_out)
    runner.step()
    assert runner.plan.sat_share == pytest.approx(1.0)


def test_generator_throttles_instead_of_wasting_fuel():
    state = EnergyState(soc_kwh=config.START_BATTERY_KWH)          # full battery
    f = apply_dispatch(state, DispatchPlan(gen_kw=40), 0.0, 0.1)
    assert f.gen_kw == pytest.approx(max(config.GEN_MIN_KW, state.base_load_kw + f.sat_kw))
    assert f.gen_kw + f.discharge_kw == pytest.approx(f.load_kw + f.charge_kw + f.curtailed_kw)


def test_no_fuel_means_no_generator():
    state = EnergyState(soc_kwh=40, fuel_available=False)
    assert NaiveController().dispatch(state, 0, None).gen_kw == 0
    assert apply_dispatch(state, DispatchPlan(gen_kw=40), 0.0, 0.1).gen_kw == 0
