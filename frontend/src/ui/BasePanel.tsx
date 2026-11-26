import type { Settlement } from "../types";

export default function BasePanel({ bases, credits, selected, onSelect }: {
  bases: Settlement[]; credits: number; selected: string | null; onSelect(base: Settlement): void;
}) {
  if (!bases.length) return null;
  return <nav className="bases panel" aria-label="Your bases">
    {bases.map((base, i) => <button key={base.id}
      className={`base-card${selected === base.id ? " active" : ""}`} onClick={() => onSelect(base)}>
      <b>{i < 9 && <kbd>{i + 1}</kbd>} Base {i + 1} · {base.lat.toFixed(1)}°, {base.lon.toFixed(1)}°</b>
      <span>Battery {base.battery.soc_kwh.toFixed(0)} / {base.battery.capacity_kwh.toFixed(0)} kWh</span>
      <div className="bar"><div style={{ width: `${100 * base.battery.soc_kwh / base.battery.capacity_kwh}%`, background: "#4a9fe0" }} /></div>
      <span>Consumption {base.flows.load_kw.toFixed(1)} kW</span>
      <span>HP {base.hp.toFixed(0)} / {base.max_hp}</span>
      <div className="bar"><div style={{ width: `${100 * base.hp / base.max_hp}%`, background: "#6fe39a" }} /></div>
      <span title="Credits are shared by all your bases">Credits {credits.toFixed(0)} · shared</span>
      <span>Income +{base.flows.income_per_h.toFixed(1)} cr/h</span>
    </button>)}
  </nav>;
}
