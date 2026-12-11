import type { Snapshot } from "../types";

export default function GameOver({ result, canRestart, onRestart }: {
  result: NonNullable<Snapshot["result"]>; canRestart: boolean; onRestart(): void;
}) {
  const winner = result.players.find((p) => p.id === result.winner_id);
  return <div className="game-over"><section className="panel" role="dialog" aria-modal="true" aria-label="Match results">
    <h1>{winner ? `${winner.name} wins` : "Draw"}</h1>
    <p>{result.reason === "economic" ? "Economic victory" : "Last colony standing"}</p>
    <div className="results-scroll"><table>
      <thead><tr><th>Commander</th><th>Earned cr</th><th>Fuel cr</th><th>Wear cr</th><th>Unmet kWh</th><th>Blackout h</th><th>Charge service</th><th>Peak gen kW</th></tr></thead>
      <tbody>{result.players.map((p) => <tr key={p.id}>
        <th style={{ color: p.color }}>{p.name}</th><td>{p.lifetime_credits.toFixed(0)}</td>
        <td>{p.metrics.fuel_credits.toFixed(1)}</td><td>{p.metrics.wear_credits.toFixed(1)}</td>
        <td>{p.metrics.unmet_kwh.toFixed(1)}</td><td>{p.metrics.blackout_hours.toFixed(1)}</td>
        <td>{p.metrics.service_pct.toFixed(0)}%</td><td>{p.metrics.peak_gen_kw.toFixed(1)}</td>
      </tr>)}</tbody>
    </table></div>
    {canRestart ? <button onClick={onRestart}>Restart match</button>
      : <p className="hint">Waiting for the host to restart the match.</p>}
  </section></div>;
}
