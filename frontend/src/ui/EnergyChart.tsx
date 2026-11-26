import type { HistorySample } from "../types";

const W = 320;
const H = 130;
const LEFT = 28;
const RIGHT = 30;
const WINDOW_H = 24;

const SUPPLY = [
  { key: "solar", label: "Solar", color: "#f2b134" },
  { key: "gen", label: "Generator", color: "#e0533d" },
  { key: "discharge", label: "Battery", color: "#4a9fe0" },
] as const;

/** Rolling one-sol view: stacked supply, load line, state-of-charge line (right axis). */
export default function EnergyChart({ history }: { history: HistorySample[] }) {
  if (history.length < 2) return <p className="hint">Energy chart fills in as time passes…</p>;
  const end = history[history.length - 1].t_h;
  const peak = Math.max(20, ...history.map((s) => Math.max(s.solar + s.gen + s.discharge, s.load)));
  const max = Math.ceil(peak / 20) * 20;
  const x = (t: number) => LEFT + ((t - (end - WINDOW_H)) / WINDOW_H) * (W - LEFT - RIGHT);
  const y = (v: number) => H - 4 - (v / max) * (H - 10);
  const line = (value: (s: HistorySample) => number) =>
    history.map((s) => `${x(s.t_h).toFixed(1)},${y(value(s)).toFixed(1)}`).join(" ");

  let floor = history.map(() => 0);
  const areas = SUPPLY.map(({ key, color }) => {
    const top = history.map((s, i) => floor[i] + s[key]);
    const points = [
      ...history.map((s, i) => `${x(s.t_h)},${y(top[i])}`),
      ...history.map((s, i) => `${x(s.t_h)},${y(floor[i])}`).reverse(),
    ].join(" ");
    floor = top;
    return <polygon key={key} points={points} fill={color} opacity={0.85} />;
  });

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Energy supply, load and battery charge">
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(max * f)} y2={y(max * f)} className="grid" />
            <text x={LEFT - 4} y={y(max * f) + 3} textAnchor="end">{max * f}</text>
            <text x={W - RIGHT + 4} y={y(max * f) + 3}>{f * 100}%</text>
          </g>
        ))}
        {areas}
        <polyline points={line((s) => s.load)} fill="none" stroke="#fff" strokeWidth={1.5} />
        <polyline points={line((s) => s.soc * max)} fill="none" stroke="#6fe39a" strokeWidth={1.5} strokeDasharray="4 2" />
      </svg>
      <figcaption>
        {SUPPLY.map((s) => <span key={s.key}><i style={{ background: s.color }} />{s.label}</span>)}
        <span><i style={{ background: "#fff" }} />Load</span>
        <span><i style={{ background: "#6fe39a" }} />Charge %</span>
        <em>kW, last sol</em>
      </figcaption>
    </figure>
  );
}
