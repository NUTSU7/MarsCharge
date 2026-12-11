"""Reactive controller: state-of-charge hysteresis on the generator, everything else always on."""
from app import config
from app.energy.forecast import Forecast
from app.energy.model import DispatchPlan, EnergyState


class NaiveController:
    name = "naive"
    reactive = True                   # re-evaluated every physics step, ignores the forecast

    def dispatch(self, state: EnergyState, t_h: float, forecast: Forecast | None) -> DispatchPlan:
        soc = state.soc_kwh / state.capacity_kwh if state.capacity_kwh else 0.0
        on = state.gen_on
        if soc < config.NAIVE_GEN_ON_SOC:
            on = True
        elif soc >= config.NAIVE_GEN_OFF_SOC:
            on = False
        return DispatchPlan(
            gen_kw=state.gen_max_kw if on and state.has_generator else 0.0,
            sat_share=1.0,
            charge_kw={r.id: r.max_power_kw for r in state.requests},
        )
