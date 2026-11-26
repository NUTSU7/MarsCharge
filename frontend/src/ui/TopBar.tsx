import { useState } from "react";
import type { GameConfig, Snapshot } from "../types";

interface Props {
  snap: Snapshot;
  config: GameConfig;
  onStartDuel(seed: number): void;
}

export default function TopBar({ snap, config, onStartDuel }: Props) {
  const [seed, setSeed] = useState(42);
  const own = snap.settlements.filter((s) => s.owner === snap.you.id && !s.duel);
  const sum = (f: (s: (typeof own)[number]) => number) => own.reduce((total, s) => total + f(s), 0);
  const sol = Math.floor(snap.t / config.sol_seconds) + 1;
  const busy = snap.duel !== null && snap.duel.owner !== snap.you.id;

  const stat = (label: string, value: string) => (
    <div className="stat">
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );

  return (
    <header className="topbar panel">
      <strong style={{ color: snap.you.color }}>MarsCharge · {snap.you.name}</strong>
      {stat("Sol", String(sol))}
      {stat("Credits", snap.you.credits.toFixed(0))}
      {stat("Stored", `${sum((s) => s.battery.soc_kwh).toFixed(0)} / ${sum((s) => s.battery.capacity_kwh).toFixed(0)} kWh`)}
      {stat("Generation", `${sum((s) => s.flows.solar_used_kw + s.flows.gen_kw).toFixed(1)} kW`)}
      {stat("Demand", `${sum((s) => s.flows.load_kw).toFixed(1)} kW`)}
      {stat("Fuel / h", sum((s) => s.flows.fuel_per_h).toFixed(1))}
      <div className="duel-start">
        <label>
          Seed
          <input type="number" min={0} value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
        </label>
        <button disabled={busy} onClick={() => onStartDuel(Math.max(0, Math.floor(seed)))}>
          {snap.duel ? "Restart duel" : "Controller Duel"}
        </button>
      </div>
    </header>
  );
}
