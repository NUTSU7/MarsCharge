"""Per-settlement metric accumulators."""
from dataclasses import asdict, dataclass

from app import config
from app.energy.model import Flows


@dataclass
class Metrics:
    fuel_credits: float = 0.0
    fuel_kwh: float = 0.0
    gen_starts: int = 0
    throughput_kwh: float = 0.0
    peak_gen_kw: float = 0.0
    unmet_kwh: float = 0.0
    blackout_hours: float = 0.0
    requests_met: int = 0
    requests_missed: int = 0
    credits_earned: float = 0.0
    curtailed_kwh: float = 0.0
    start_soc_kwh: float = 0.0
    soc_kwh: float = 0.0

    def record(self, f: Flows, soc_kwh: float, dt_h: float) -> None:
        self.fuel_credits += f.fuel_cost
        self.fuel_kwh += f.gen_kw * dt_h
        self.gen_starts += f.gen_started
        self.throughput_kwh += (f.charge_kw + f.discharge_kw) * dt_h
        self.peak_gen_kw = max(self.peak_gen_kw, f.gen_kw)
        self.unmet_kwh += f.unmet_kw * dt_h
        self.blackout_hours += dt_h if f.unmet_kw > 0.01 else 0.0
        self.credits_earned += f.income
        self.curtailed_kwh += f.curtailed_kw * dt_h
        self.soc_kwh = soc_kwh

    @property
    def wear_credits(self) -> float:
        return self.throughput_kwh * config.WEAR_COST_PER_KWH

    @property
    def service_pct(self) -> float:
        total = self.requests_met + self.requests_missed
        return 100.0 * self.requests_met / total if total else 100.0

    @property
    def equalized_fuel_credits(self) -> float:
        """Fuel bill with the change in stored energy valued at fuel cost."""
        return self.fuel_credits - (self.soc_kwh - self.start_soc_kwh) * config.FUEL_COST_PER_KWH

    @property
    def net_credits(self) -> float:
        return self.credits_earned - self.equalized_fuel_credits - self.wear_credits

    def as_dict(self) -> dict:
        d = asdict(self) | {
            "wear_credits": self.wear_credits,
            "service_pct": self.service_pct,
            "equalized_fuel_credits": self.equalized_fuel_credits,
            "net_credits": self.net_credits,
        }
        return {k: round(v, 3) for k, v in d.items()}
