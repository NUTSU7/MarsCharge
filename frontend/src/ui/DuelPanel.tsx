import type { Metrics, Snapshot } from "../types";

// [metric, label, decimals, +1 when higher is better / -1 when lower is better]
const ROWS: [keyof Metrics, string, number, 1 | -1][] = [
  ["fuel_credits", "Fuel credits", 0, -1],
  ["equalized_fuel_credits", "Fuel − reserve gain", 0, -1],
  ["gen_starts", "Generator starts", 0, -1],
  ["wear_credits", "Battery wear", 1, -1],
  ["unmet_kwh", "Unmet kWh", 1, -1],
  ["blackout_hours", "Blackout hours", 1, -1],
  ["service_pct", "Charging service %", 0, 1],
  ["credits_earned", "Credits earned", 0, 1],
  ["curtailed_kwh", "Curtailed kWh", 0, -1],
  ["soc_kwh", "Stored kWh", 0, 1],
  ["net_credits", "Net credits", 0, 1],
];

interface Props {
  snap: Snapshot;
  onSelect(id: string): void;
  onStop(): void;
}

export default function DuelPanel({ snap, onSelect, onStop }: Props) {
  const duel = snap.duel;
  if (!duel || duel.owner !== snap.you.id) return null;
  const find = (id: string) => snap.settlements.find((s) => s.id === id);
  const naive = find(duel.settlements.naive);
  const opt = find(duel.settlements.optimized);
  if (!naive?.metrics || !opt?.metrics) return null;
  const total = duel.sols * 24;

  return (
    <section className="duel panel">
      <h2>
        Controller Duel <small>seed {duel.seed} · ×{duel.speed} speed</small>
        <button onClick={onStop}>End</button>
      </h2>
      <progress max={total} value={duel.elapsed_h} />
      <p className="hint">
        {duel.finished ? "Finished" : `Sol ${Math.min(duel.sols, Math.floor(duel.elapsed_h / 24) + 1)} of ${duel.sols}`}
        {naive.storm_attenuation > 0.01 && ` · storm −${(naive.storm_attenuation * 100).toFixed(0)}% solar`}
      </p>
      <table>
        <thead>
          <tr>
            <th />
            <th><button onClick={() => onSelect(naive.id)}>Naive</button></th>
            <th><button onClick={() => onSelect(opt.id)}>Optimized</button></th>
            <th>Δ</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([key, label, digits, better]) => {
            const a = naive.metrics![key];
            const b = opt.metrics![key];
            const delta = Number((b - a).toFixed(digits));
            return (
              <tr key={key}>
                <td title={key === "equalized_fuel_credits" ? "Fuel bill minus the change in stored energy, valued at fuel price (negative = banked more than it burned)" : undefined}>{label}</td>
                <td>{a.toFixed(digits)}</td>
                <td>{b.toFixed(digits)}</td>
                <td className={delta === 0 ? "" : delta * better > 0 ? "good" : "bad"}>
                  {delta > 0 ? "+" : ""}{delta.toFixed(digits)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
