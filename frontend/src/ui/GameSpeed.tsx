import { useEffect, useRef, useState } from "react";
import type { GameConfig } from "../types";

export default function GameSpeed({ speed, limits, canChange, onChange }: {
  speed: number; limits: GameConfig["game_speed"]; canChange: boolean; onChange(speed: number): void;
}) {
  const [draft, setDraft] = useState(speed);
  const dragging = useRef(false);
  useEffect(() => { if (!dragging.current) setDraft(speed); }, [speed]);
  return <label className="game-speed" title={canChange ? "Changes simulation speed for everyone" : "Only the host can change game speed"}>
    <span>Game speed <output>{(canChange ? draft : speed).toFixed(2).replace(/\.?0+$/, "")}×</output></span>
    <input aria-label="Game speed" type="range" min={limits.min} max={limits.max} step={limits.step}
      disabled={!canChange} value={canChange ? draft : speed}
      onPointerDown={() => { dragging.current = true; }}
      onPointerUp={() => { dragging.current = false; }}
      onPointerCancel={() => { dragging.current = false; setDraft(speed); }}
      onBlur={() => { dragging.current = false; }}
      onChange={(e) => { const value = Number(e.target.value); setDraft(value); onChange(value); }} />
  </label>;
}
