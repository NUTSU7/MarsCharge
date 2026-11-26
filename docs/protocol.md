# MarsCharge protocol

`frontend/src/types.ts` mirrors this file. The server is authoritative; clients only send intents.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | `{"status": "ok"}` |
| `POST /api/duel` | Body `{"player_id": str, "seed": int = 42}`. Queues `start_duel`. `202` on success, `404` if the player never connected, `422` on a bad body. |
| `WS /ws/{player_id}` | One socket per player. `player_id` matches `[A-Za-z0-9_-]{1,40}`. Reconnecting with the same id resumes that player. |

When the room is full, a new id takes the slot of a disconnected player who owns no settlement
and no units (their duel is removed). Close codes: `4000` invalid id, `4001` room full (5 players), `4002` replaced by a newer
connection of the same player. The client does not retry after these.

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
| `found_first_settlement` | `lat`, `lon` | One per player, at least 150 km from any settlement. |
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

## Snapshot

```text
t                       game time, real seconds since the room started
subsolar_lat, subsolar_lon
you                     {id, name, color, credits}     at or below 0 the generators of your settlements stop
players[]               {id, name, color}
settlements[]
  id, owner, lat, lon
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
                         docked_at|null, target [lat, lon]|null}
storms[]                {id, lat, lon, radius_km, bearing, speed_kmh, intensity, duel}
                        duel=true: a scripted duel storm, positioned on the duel's clock; it
                        affects only the duel settlements (the client tints it)
duel                    null | {owner, seed, sols, speed, elapsed_h, finished,
                                settlements: {naive: id, optimized: id}}
```

Angles are degrees (longitude -180..180, east positive), distances km, energy kWh, power kW.
One game-hour is 10 s and one sol is 24 game-hours.
