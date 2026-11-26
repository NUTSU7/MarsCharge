"""A settlement: buildings plus the energy plant its controller runs."""
from dataclasses import dataclass, field

from app import config
from app.energy.model import ChargeRequest, EnergyState
from app.energy.runner import EnergyRunner
from app.game.storms import StormSystem


@dataclass
class Settlement:
    id: str
    owner: str
    lat: float
    lon: float
    runner: EnergyRunner
    duel: str | None = None           # "naive" / "optimized" for the sandboxed duel pair
    battery_upgrades: int = 0
    charger_upgrades: int = 0
    hp: float = config.SETTLEMENT_HP
    turret_ready_h: list[float] = field(default_factory=list)

    @classmethod
    def found(cls, sid: str, owner: str, lat: float, lon: float, t_h: float,
              weather: StormSystem, seed: int, colony: bool = False) -> "Settlement":
        state = EnergyState()
        if colony:
            capacity = config.COLONY_BATTERY_KWH
            state = EnergyState(panels=config.COLONY_PANELS, capacity_kwh=capacity,
                                soc_kwh=capacity * config.START_SOC_FRACTION,
                                batt_power_kw=capacity * config.BATTERY_C_RATE,
                                gen_max_kw=0.0, gen_min_kw=0.0, satellites=0)
        runner = EnergyRunner(state, lat, lon, weather, t_h, "optimized", seed, label=sid)
        return cls(sid, owner, lat, lon, runner)

    @property
    def energy(self) -> EnergyState:
        return self.runner.state

    @property
    def controller(self) -> str:
        return self.runner.controller.name

    @property
    def next_battery_cost(self) -> float | None:
        costs = config.BATTERY_UPGRADE_COSTS
        return costs[self.battery_upgrades] if self.battery_upgrades < len(costs) else None

    @property
    def next_panel_cost(self) -> float:
        extra = max(0, self.energy.panels - config.START_PANELS)
        return round(config.PANEL_COST * config.PANEL_COST_GROWTH ** extra)

    @property
    def launch_energy_kwh(self) -> float:
        owned = max(0, self.energy.satellites - 1)
        return config.SAT_LAUNCH_ENERGY_KWH + config.SAT_LAUNCH_ENERGY_STEP_KWH * owned

    def new_request(self, request_id: str, kwh: float, max_kw: float,
                    source_id: str) -> ChargeRequest:
        return ChargeRequest(request_id, kwh, self.runner.t_h + config.UNIT_CHARGE_DEADLINE_H,
                             max_kw, source_id)

    def add_panel(self) -> None:
        self.energy.panels += 1
        self.runner.dirty = True

    def upgrade_battery(self) -> None:
        self.energy.capacity_kwh += config.BATTERY_UPGRADE_KWH
        self.energy.batt_power_kw = self.energy.capacity_kwh * config.BATTERY_C_RATE
        self.battery_upgrades += 1
        self.runner.dirty = True

    def upgrade_charger(self) -> None:
        self.energy.charger_kw += config.CHARGER_UPGRADE_KW
        self.charger_upgrades += 1
        self.runner.dirty = True

    def launch_satellite(self) -> None:
        self.energy.soc_kwh -= self.launch_energy_kwh
        self.energy.satellites += 1
        self.runner.dirty = True
