import type { Command, GameConfig, Settlement, UnitType } from "../types";
import EnergyChart from "./EnergyChart";

interface Props {
  settlement: Settlement;
  config: GameConfig;
  credits: number;
  mine: boolean;
  send(command: Command): void;
}

export default function SettlementPanel({ settlement: s, config, credits, mine, send }: Props) {
  const editable = mine && !s.duel;
  const { costs, upgrades, limits } = config;
  const build = (type: "build_panel" | "upgrade_battery" | "upgrade_charger" | "launch_satellite" | "build_turret") =>
    () => send({ type, settlement_id: s.id });
  const f = s.flows;

  return (
    <aside className="settlement panel">
      <h2>
        {s.duel ? `Duel · ${s.duel}` : mine ? "Settlement" : "Foreign settlement"}
        <small>{s.lat.toFixed(1)}°, {s.lon.toFixed(1)}°</small>
      </h2>
      {s.storm_attenuation > 0.01 && (
        <p className="warning">Dust storm: solar −{(s.storm_attenuation * 100).toFixed(0)}%</p>
      )}
      {!s.fuel_available && <p className="warning">Out of credits: generator offline</p>}
      {f.unmet_kw > 0.01 && <p className="warning">Blackout: {f.unmet_kw.toFixed(1)} kW unmet</p>}
      <dl>
        {!s.duel && <><dt>Health</dt><dd>{s.hp.toFixed(0)} / {s.max_hp}</dd><dt>Turrets</dt><dd>{s.turrets} · work through blackouts</dd></>}
        <dt>Solar</dt><dd>{f.solar_kw.toFixed(1)} kW · {s.panels} panels</dd>
        <dt>Generator</dt><dd>{f.gen_kw.toFixed(1)} kW</dd>
        <dt>Load</dt><dd>{f.load_kw.toFixed(1)} kW (vehicles {f.ev_kw.toFixed(1)})</dd>
        <dt>Battery</dt><dd>{s.battery.soc_kwh.toFixed(0)} / {s.battery.capacity_kwh.toFixed(0)} kWh</dd>
        <dt>Charger</dt><dd>{s.charger.kw.toFixed(0)} kW · {s.pending_requests} waiting</dd>
        <dt>Satellites</dt><dd>{s.satellites} · +{f.income_per_h.toFixed(1)} credits/h</dd>
      </dl>

      {mine && (
        <div className="toggle">
          <span>Controller</span>
          {(["naive", "optimized"] as const).map((name) => (
            <button
              key={name}
              className={s.controller === name ? "active" : ""}
              disabled={!editable}
              onClick={() => send({ type: "set_controller", settlement_id: s.id, controller: name })}
            >
              {name}
            </button>
          ))}
          {s.controller === "optimized" && s.solve_ms !== undefined && <em>{s.solve_ms.toFixed(0)} ms</em>}
        </div>
      )}

      {editable && (
        <>
          <div className="actions">
            <button disabled={credits < costs.turret || s.turrets >= limits.turrets} onClick={build("build_turret")}>Build turret<span>{costs.turret} cr · {s.turrets}/{limits.turrets}</span></button>
            <button disabled={credits < s.next_panel_cost || s.panels >= limits.panels} onClick={build("build_panel")}>
              Solar panel +{upgrades.panel_kw} kW<span>{s.next_panel_cost} cr</span>
            </button>
            <button
              disabled={s.battery.next_cost === null || credits < s.battery.next_cost}
              onClick={build("upgrade_battery")}
            >
              Battery +{upgrades.battery_kwh} kWh
              <span>{s.battery.next_cost === null ? "max" : `${s.battery.next_cost} cr`}</span>
            </button>
            <button
              disabled={credits < costs.charger || s.charger.upgrades >= limits.charger_upgrades}
              onClick={build("upgrade_charger")}
            >
              Charger +{upgrades.charger_kw} kW<span>{costs.charger} cr</span>
            </button>
            <button
              disabled={s.battery.soc_kwh < s.launch_energy_kwh || s.satellites >= limits.satellites}
              title={s.launch_energy_kwh > s.battery.capacity_kwh ? "Upgrade the battery to store enough for this launch" : undefined}
              onClick={build("launch_satellite")}
            >
              Launch satellite<span>{s.launch_energy_kwh} kWh</span>
            </button>
          </div>
          <h3>Build units</h3>
          <div className="actions">
            {(Object.keys(config.unit_types) as UnitType[]).map((type) => (
              <button
                key={type}
                disabled={credits < config.unit_types[type].cost}
                onClick={() => send({ type: "spawn_unit", settlement_id: s.id, unit_type: type })}
              >
                <b>{type}</b><span>{config.unit_types[type].cost} cr</span>
              </button>
            ))}
          </div>
        </>
      )}
      {s.history && <EnergyChart history={s.history} />}
    </aside>
  );
}
