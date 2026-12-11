"""The seeded Controller Duel: identical plants, arrivals and storms for both controllers."""
from dataclasses import dataclass, replace

import numpy as np

from app import config
from app.energy.model import ChargeRequest, EnergyState
from app.energy.runner import EnergyRunner
from app.game import clock, geo
from app.game.storms import Storm, StormSystem


@dataclass
class DuelScenario:
    seed: int
    sols: int
    start_h: float
    lon: float
    arrivals: list[tuple[float, ChargeRequest]]
    storms: list[Storm]

    @property
    def total_steps(self) -> int:
        return round(self.sols * config.HOURS_PER_SOL / config.SIM_STEP_H)

    def site(self, controller: str) -> tuple[float, float]:
        sign = 1.0 if controller == "naive" else -1.0
        return sign * config.DUEL_SITE_LAT, self.lon

    def make_state(self) -> EnergyState:
        return EnergyState(
            panels=config.DUEL_PANELS,
            satellites=config.DUEL_SATELLITES,
            capacity_kwh=config.DUEL_BATTERY_KWH,
            soc_kwh=config.DUEL_BATTERY_KWH * config.DUEL_START_SOC_FRACTION,
            charger_kw=config.DUEL_CHARGER_KW,
        )

    def make_runner(self, controller: str) -> EnergyRunner:
        lat, lon = self.site(controller)
        return EnergyRunner(self.make_state(), lat, lon, StormSystem(storms=self.storms),
                            self.start_h, controller, seed=self.seed, label=f"duel-{controller}")

    def add_arrivals(self, runner: EnergyRunner) -> None:
        """Queue the vehicles that arrive during the runner's next step."""
        index = runner.steps
        for offset_h, request in self.arrivals:
            if round(offset_h / config.SIM_STEP_H) == index:
                runner.state.requests.append(
                    replace(request, deadline_h=self.start_h + request.deadline_h))


def build_duel(seed: int = config.DUEL_SEED, sols: int = config.DUEL_SOLS,
               start_h: float = 0.0, storm_id_base: int = 100000) -> DuelScenario:
    rng = np.random.default_rng(seed)
    sub_lon = clock.subsolar_point(start_h * config.HOUR_SECONDS)[1]
    lon = geo.wrap_lon(sub_lon + (config.DUEL_START_LOCAL_H - 12.0) * 15.0)
    duration = sols * config.HOURS_PER_SOL

    arrivals = []
    for sol in range(sols):
        times = np.sort(rng.uniform(0, config.HOURS_PER_SOL, config.DUEL_ARRIVALS_PER_SOL))
        for i, hour in enumerate(times):
            at = round((sol * config.HOURS_PER_SOL + float(hour)) / config.SIM_STEP_H) * config.SIM_STEP_H
            energy = float(rng.uniform(*config.DUEL_ARRIVAL_ENERGY_KWH))
            slack = float(rng.uniform(*config.DUEL_ARRIVAL_SLACK_H))
            deadline = at + slack
            # Only vehicles whose deadline falls inside the duel, so nobody can win by postponing.
            if deadline <= duration:
                arrivals.append((at, ChargeRequest(f"duel-{sol}-{i}", energy, deadline,
                                                   config.DUEL_ARRIVAL_MAX_KW)))

    storms = []
    for i, (born, west_km, speed, radius, intensity, life) in enumerate(config.DUEL_STORMS):
        if born >= duration:
            continue
        lat0, lon0 = geo.destination(0.0, lon, 270.0, west_km)
        storms.append(Storm(storm_id_base + i, lat0, lon0, radius, 90.0,
                            speed * float(rng.uniform(0.95, 1.05)), intensity,
                            start_h + born, life))
    return DuelScenario(seed, sols, start_h, lon, arrivals, storms)


def run_headless(controller: str, seed: int = config.DUEL_SEED,
                 sols: int = config.DUEL_SOLS) -> EnergyRunner:
    scenario = build_duel(seed, sols)
    runner = scenario.make_runner(controller)
    for _ in range(scenario.total_steps):
        scenario.add_arrivals(runner)
        runner.step()
    return runner
