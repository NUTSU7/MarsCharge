import type { Unit } from "../types";

interface Props {
  units: Unit[];
  selected: Set<string>;
  onSelect(id: string): void;
  onFound(id: string): void;
}

const bar = (value: number, max: number, color: string) => (
  <div className="bar"><div style={{ width: `${(100 * value) / max}%`, background: color }} /></div>
);

export default function UnitPanel({ units, selected, onSelect, onFound }: Props) {
  if (!units.length) return null;
  return (
    <footer className="units panel">
      {units.map((u) => (
        <button key={u.id} className={selected.has(u.id) ? "unit active" : "unit"} onClick={() => onSelect(u.id)}>
          <b>{u.type}</b>
          <span>HP {u.hp}/{u.max_hp}</span>
          {bar(u.hp, u.max_hp, "#6fe39a")}
          <span>{u.battery_kwh.toFixed(1)}/{u.battery_max_kwh} kWh</span>
          {bar(u.battery_kwh, u.battery_max_kwh, "#4a9fe0")}
          <em>
            {u.battery_kwh <= 0.001 ? "depleted"
              : u.returning ? "returning to charge"
              : u.moving ? "moving"
              : u.docked_at ? (u.battery_max_kwh - u.battery_kwh > 0.5 ? "charging" : "docked")
              : "idle"}
          </em>
        </button>
      ))}
      {units.filter((u) => selected.has(u.id) && u.type === "pioneer").map((u) => <button key={`found-${u.id}`} disabled={u.moving} onClick={() => onFound(u.id)}>Found colony<br />(consumes Pioneer)</button>)}
    </footer>
  );
}
