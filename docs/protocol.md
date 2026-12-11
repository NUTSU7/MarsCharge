# MarsCharge protocol

`frontend/src/types.ts` mirrors this file. The server is authoritative; clients only send intents.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | `{"status": "ok"}` |
| `POST /api/duel` | Body `{"player_id": str, "seed": int = 42}`. Queues `start_duel`. `202` on success, `404` if the player never connected, `422` on a bad body. |
| `WS /ws/{player_id}` | One socket per player. `player_id` matches `[A-Za-z0-9_-]{1,40}`. Reconnecting with the same id resumes that player. |

When the room is full, a new id takes the slot of a disconnected player who owns no settlement
and no units (their duel is removed). Close codes: `4000` invalid id, `4001` room full (4 players), `4002` replaced by a newer
connection of the same player, `4003` match started (new IDs cannot join after Start).
The client does not retry after these. Existing player IDs always reconnect, even after elimination.

## Server to client

- `{"type": "welcome", "player_id", "config"}`: once per connection. `config` holds
  `mars_radius_km`, `sol_seconds`, `hour_seconds`, `costs{charger}` (panel and launch prices are per settlement, see the snapshot),
  `upgrades{panel_kw, battery_kwh, charger_kw}`, `limits{panels, satellites, charger_upgrades}`,
  `unit_types{name: {cost, hp, speed, battery, range_km_full, charge_kw, vision_km}}`, `duel_sols`, `duel_speed`.
- `{"type": "error", "message"}`: a command of yours was rejected.
- `{"type": "snapshot", ...}`: 5 Hz, built only by `build_view(room, player_id)`.

## Client to server

JSON objects with a `type`. Commands are queued and applied at the next 10 Hz tick. Messages over
4000 characters or arriving while 1000 commands are queued are dropped.

| type | fields | rules |
|---|---|---|
| `join_lobby` | `name` | Trimmed printable name, 1–24 characters. Assigns the existing player's colour. Lobby only. |
| `found_first_settlement` | `lat`, `lon` | Lobby landing selection; requires a name, at least 650 km from other connected players' choices. May be changed until Start. |
| `start_match` | none | First connected named player is host. Every connected named player must have a valid landing. Creates their starter settlements atomically; freezes participant IDs. |
| `restart_match` | none | Current host only; allowed during play or after game over. Returns everyone to the lobby, preserving player IDs/names/colours/connections while resetting game state, landing choices, credits, metrics, fog and duel. Pending commands from the previous match are discarded. |
| `set_game_speed` | `speed` | Current host only, in lobby or during play; 0.25–4.0 in 0.25 increments. Rejects booleans, non-finite values and updates after game over. Shared by all players, reset to 1× on restart. |
| `found_settlement` | `unit_id` | Own stationary Pioneer, at least 150 km from every non-duel settlement. Consumes Pioneer. Colony: 1 panel, 50 kWh capacity at 80%, 25 kW charger, no generator/satellite. |
| `build_turret` | `settlement_id` | 250 credits, max 3 per settlement, no power draw. |
| `build_panel` | `settlement_id` | `next_panel_cost` credits (120 × 1.05 per extra panel), max 40 panels. |
| `upgrade_battery` | `settlement_id` | +200 kWh for 200 / 350 / 600 / 900 / 1300 credits. Battery power scales to 0.25 kW per kWh. |
| `upgrade_charger` | `settlement_id` | +25 kW for 150 credits, max 6. |
| `launch_satellite` | `settlement_id` | `launch_energy_kwh` from the battery (150, +100 per satellite owned beyond the first), max 10. |
| `set_controller` | `settlement_id`, `controller` | `"naive"` or `"optimized"`. |
| `spawn_unit` | `settlement_id`, `unit_type` | `infantry`, `drone`, `tank`, `pioneer`; costs credits; max 60 per player. |
| `move_units` | `unit_ids`, `lat`, `lon` | Own units only. A group is spread around the point. Cancels their charging. |
| `start_duel` | `seed` (optional int, 0 to 2^31-1) | Replaces your duel. Rejected while another player's duel exists. |
| `stop_duel` | none | Removes your duel. |

Settlement commands need a settlement you own that is not part of a duel.
Gameplay commands require a started, unfinished match and a participating player.
The duel commands remain available before, during, and after a match.

## Snapshot

```text
t                       simulation seconds since round reset; advances at game_speed per real second
game_speed              shared multiplier, 0.25..4.0
subsolar_lat, subsolar_lon
you                     {id, name, color, credits, lifetime_credits, named, landing: [lat,lon]|null, eliminated: bool}
                        at or below 0 credits the generators stop; lifetime_credits never decreases
players[]               {id, name, color, connected, ready} (named players only)
lobby                   {host_id: id|null, started: bool, round_id: int}
                        round_id increments on restart; clients clear selection and camera-focus bookkeeping
settlements[]
  id, owner, lat, lon
  hp, max_hp, turrets
  duel                  null | "naive" | "optimized"
  controller            "naive" | "optimized"
  panels, satellites
  next_panel_cost       credits for the next panel
  launch_energy_kwh     battery energy the next satellite launch needs
  fuel_available        false while the owner has no credits (generator offline)
  battery               {soc_kwh, capacity_kwh, upgrades, next_cost|null}
  charger               {kw, upgrades}
  storm_attenuation     0..1
  flows                 {solar_kw (available), solar_used_kw, gen_kw, charge_kw, discharge_kw,
                         load_kw, ev_kw, sat_kw, unmet_kw, curtailed_kw, fuel_per_h, income_per_h}
  pending_requests      number of open charge requests
  -- owner only --
  metrics               {fuel_credits, fuel_kwh, gen_starts, throughput_kwh, peak_gen_kw, unmet_kwh,
                         blackout_hours, requests_met, requests_missed, credits_earned,
                         curtailed_kwh, start_soc_kwh, soc_kwh, wear_credits, service_pct,
                         equalized_fuel_credits, net_credits}
  history[]             up to 48 samples, one per half game-hour:
                        {t_h, solar, gen, discharge, charge, load (kW), soc (0..1)}
  solve_ms              duration of the last dispatch
units[]                 {id, owner, type, lat, lon, hp, max_hp, battery_kwh, battery_max_kwh,
                         vision_km, damage|null, range_km|null, fire_rate|null, moving,
                         docked_at|null, target [lat, lon]|null, returning: bool}
                        enemy movement targets and docking IDs are redacted
ghosts[]                {id, owner, lat, lon, last_seen_t} (remembered enemy settlements only)
fog                     {width: 180, height: 90, cells: string}
                        row-major from south to north, west to east; 2° cell centres
                        '0' unexplored, '1' explored outside vision, '2' currently visible
orbits[]                {owner, duel: null|"naive"|"optimized", satellites: count}
                        global satellite totals; no hidden settlement IDs or coordinates
result                  null | {winner_id: id|null, reason: "conquest"|"economic"|"draw",
                                players: [{id, name, color, lifetime_credits, metrics}]}
sound_cursor            monotonically increasing per-viewer event sequence, reset on match restart
sound_events[]          {id, sound, t}; recent audible events, retained for up to 2 real seconds
                        id is per-viewer; clients ignore ids <= their last cursor
storms[]                {id, lat, lon, radius_km, bearing, speed_kmh, intensity, duel}
                        duel=true: a scripted duel storm, positioned on the duel's clock; it
                        affects only the duel settlements (the client tints it)
duel                    null | {owner, seed, sols, speed, elapsed_h, finished,
                                settlements: {naive: id, optimized: id}}
```

Angles are degrees (longitude -180..180, east positive), distances km, energy kWh, power kW.
At 1×, one game-hour is 10 real seconds and one sol is 24 game-hours. At speed S, real duration
is divided by S. The welcome config includes `game_speed{min,max,step,default}`. All physics uses
fixed 0.1 simulation-second steps with a fractional step budget for slow/fractional speeds, while
server ticks and broadcasts remain 10/5 Hz in wall time. Changing speed does not jump the clock.
Client movement animations, orbit dots and decorative planet rotation use the shared speed.
Sound-history expiry uses wall time, so accelerated simulation cannot drop fresh audio events.

Sound events are generated only after successful actions or actual combat. Economy sounds go
only to the owner; combat sounds go to owners, current observers and eliminated spectators, using
vision at the event time. Events do not expose entity IDs, coordinates or hidden combat counts.
Own/enemy destruction clips differ. Victory and defeat sounds are emitted once; elimination
does not produce a second defeat clip when another player later wins. Initial/reconnect snapshots
establish the audio cursor without replaying history. Restart clears the event queue and cursors.

An eliminated participant (no non-duel settlements left) receives all remaining settlements and
units, no ghosts, and a fog grid entirely filled with '2'. Active players and lobby players retain
the regular information boundaries. Private energy history/metrics and enemy order targets remain
owner-only even for spectators.

Entity visibility uses exact great-circle distance to the union of the viewer's units and
settlements, independently of the sampled terrain grid. Own entities and duel sites are always
included. Enemy entities are omitted outside current sight; ghosts contain only last-seen identity,
owner and position. A destroyed ghost disappears when its old position is revisited. Exploration
continues for disconnected players. Storms and satellite totals are globally visible.

Combat resolves simultaneous volleys: nearest visible enemy in range, stable ID tie-break.
Fire rates are shots per game-hour; firing costs each unit's `shot_kwh`. Pioneers are unarmed.
Returning units prioritise recharging. Manual movement overrides automatic return until docking.
Turrets fire independently of energy availability. Dead entities are removed with their charging
requests. The last settlement owner wins when at least two players started; simultaneous total
destruction draws. Lifetime satellite income of 25,000 credits wins economically, including income
from destroyed colonies and excluding duels. Gameplay freezes at the result; the duel can continue.
