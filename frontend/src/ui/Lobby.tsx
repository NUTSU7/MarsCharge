import { useState } from "react";
import type { Command, GameConfig, Snapshot } from "../types";

export default function Lobby({ snap, config, send }: {
  snap: Snapshot; config: GameConfig; send(command: Command): void;
}) {
  const [name, setName] = useState("");
  const ready = snap.players.filter((p) => p.connected);
  return <aside className="lobby panel">
    <h2>MarsCharge lobby</h2>
    {!snap.you.named ? <form onSubmit={(e) => { e.preventDefault(); send({ type: "join_lobby", name: name.trim() }); }}>
      <label>Commander name <input autoFocus maxLength={config.limits.player_name} value={name} onChange={(e) => setName(e.target.value)} /></label>
      <button disabled={!name.trim()}>Join room</button>
    </form> : <>
      <p>Click the globe to choose or change your landing site. Sites must be {config.min_landing_spacing_km} km apart.</p>
      <p>{snap.you.landing ? `Landing: ${snap.you.landing[0].toFixed(1)}°, ${snap.you.landing[1].toFixed(1)}°` : "Choose a landing site to get ready."}</p>
    </>}
    <ul>{ready.map((p) => <li key={p.id} style={{ color: p.color }}>
      {p.name}{p.id === snap.lobby.host_id ? " · host" : ""} · {p.ready ? "ready" : "choosing site"}
    </li>)}</ul>
    <p className="hint">{ready.length}/{config.limits.players} players · solo economy play is available</p>
    {snap.you.id === snap.lobby.host_id
      ? <button disabled={!ready.length || ready.some((p) => !p.ready)} onClick={() => send({ type: "start_match" })}>Start match</button>
      : snap.you.named && <p>Waiting for the host to start.</p>}
    <p className="hint">Win by keeping the last settlement or earning {config.victory_lifetime_credits.toLocaleString()} lifetime credits. Controller Duel runs independently.</p>
  </aside>;
}
