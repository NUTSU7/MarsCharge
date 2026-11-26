# Handoff: Part 1 → Part 2

## What works

- Dockerized app (`docker compose up --build`, port 8080), built and run on arm64.
- Room with 10 Hz tick, 5 Hz snapshots, queued commands, up to 5 players with colours.
- Settlement economy: found, panels, battery and charger upgrades, satellite launches, income,
  fuel cost, naive/optimized toggle.
- Units: spawn, select, group move on great circles, battery drain, docking and recharging through
  `ChargeRequest`.
- Seeded moving dust storms, day/night.
- Controller Duel (button or `POST /api/duel`), live metrics with deltas.
- Frontend: globe with terminator shading, storm discs, markers, satellites, HUD, energy chart.

Run instructions are in the [README](README.md), the wire format in
[docs/protocol.md](docs/protocol.md).

## Results

`python scripts/benchmark.py --sols 5 --seed 42` (in the container; same table on the host):

| metric | naive | optimized | delta |
|---|---:|---:|---:|
| Fuel credits | 1110.9 | 57.6 | -1053.3 |
| Fuel, equalized reserves | 1099.6 | 132.6 | -967.0 |
| Generator starts | 7 | 1 | -6 |
| Peak generator kW | 40.0 | 12.6 | -27.4 |
| Battery throughput kWh | 1847.1 | 1467.3 | -379.8 |
| Wear credits | 36.9 | 29.3 | -7.6 |
| Unmet kWh | 0.0 | 0.0 | 0 |
| Blackout hours | 0.0 | 0.0 | 0 |
| Charging service % | 100.0 | 100.0 | 0 |
| Requests met / missed | 33 / 0 | 33 / 0 | 0 |
| Credits earned | 1076.4 | 652.9 | -423.5 |
| Curtailed kWh | 1031.3 | 574.6 | -456.7 |
| Final stored kWh | 111.4 | 25.0 | -86.4 |
| Net credits | -60.1 | 490.9 | +551.0 |

Satellites earn 0.9 credits per kWh and fuel costs 1.0, so powering them from the generator loses
money. Naive does it anyway; the optimizer sheds satellites instead, earning less gross but
+335 to +617 more net credits on seeds 1, 2, 3, 7, 42 and 99 (with 100 % charging service each time).

Solve time on an M-series Mac: mean about 8-10 ms, p95 about 15-16 ms, max about 35 ms (153
dispatches, seed 42). The "< 20 ms" target holds typically but **not on every dispatch**: when CBC
hits its 30 ms limit the LP fallback adds a few ms, and under heavy load single outliers of
200+ ms have been seen. Dispatches log at DEBUG; solves over 20 ms log a warning.

The last digit of the optimized column can move between runs or machines (see "time limit" below).

## Extension points for Part 2

| Need | Where |
|---|---|
| Fog of war | `app/game/view.py: build_view(room, player_id)` is the only state → client path. It already limits metrics and history to the owner. |
| Combat | `Unit.damage / range_km / fire_rate` (None), `Unit.hp`, `Unit.vision_km`; add stats to `config.UNIT_TYPES`, resolve in `GameRoom.tick`. |
| New commands (`found_settlement`) | One function with `@command("name")` in `app/game/commands.py`. `found_first_settlement` is separate on purpose. |
| Colony without generator or satellite | `Settlement.found` takes the default `EnergyState`; pass `panels=1, capacity_kwh=50, batt_power_kw=50 * config.BATTERY_C_RATE, gen_max_kw=0, satellites=0`. Both controllers accept `gen_max_kw=0`. |
| Auto-recharge | Move the unit near a friendly settlement; `GameRoom._dock` creates the request. Controllers only see `EnergyState.requests`. |
| Turrets | A `Settlement` field. They draw no energy, so the energy core is untouched. |
| Settlement destroyed | Remove it from `room.settlements` and clear `docked_at` on its units. |
| Lobby / names | `GameRoom.join` (evicts an idle, disconnected player when full), `GameRoom.remove_player`, `Player.connected` (set by `app/main.py`), `config.PLAYER_COLORS`. |
| Credits / fuel | `GameRoom._run_energy` books income minus fuel each step and sets `EnergyState.fuel_available` from the owner's credits. Combat spending goes through `commands._pay`. |
| Economic victory | Sum `runner.metrics.credits_earned` over a player's non-duel settlements (keep a per-player total if settlements can die). |

## Design notes

- `energy/model.apply_dispatch` is the single physics function. Game, benchmark and tests all step
  it at 0.05 game-hour through `EnergyRunner`, so the in-game duel reproduces the benchmark.
- Controllers set generator power, satellite share and per-request charge power. The battery
  absorbs the rest. Shortfalls shed satellites, then charging, then base load.
- The optimizer replans each game-hour, when a request arrives and after a build.

## Differences from the plan

- **Solver:** CBC through `pywraplp` (`config.SOLVER`). SCIP often hit a short time limit with poor
  plans that shed satellites. Generator on/off is integral for the first `BINARY_STEPS = 3` hours
  and relaxed after. If CBC returns nothing in time, a GLOP LP relaxation is used, then naive.
- **Satellite shedding:** the objective is profit. `SAT_UPTIME_BONUS_PER_KWH = 0.05` is only a
  tie-breaker, so the optimizer sheds satellites whenever their power would come from fuel.
  The acceptance test compares net credits, not gross income.
- **Generator throttling:** `apply_dispatch` throttles the generator down to its minimum load
  before dumping power, and counts any dumped generator power in `curtailed_kw`.
- **Terminal charge:** the horizon targets `max(current, 25 %)` of capacity (soft constraint).
- Ticks, including solves, run in a one-thread executor so slow solves don't stall the sockets.
  In a 45 s probe with four settlements and a duel, event-loop lag fell from 78 ms max (inline)
  to 6 ms.
- `docker-compose.dev.yml` and `POST /api/duel` are as planned.

## Tuning notes

All constants are in `backend/app/config.py`.

- Starter values match the plan table except satellite income (9 credits/h, below fuel cost).
  Added: battery starts at 80 %, charger base 25 kW.
- Anti-snowball: panels cost 120 × 1.05 per extra panel; each satellite launch needs 100 kWh more
  than the last (so more satellites need battery upgrades); battery tiers are +200 kWh for
  200 / 350 / 600 / 900 / 1300 credits, and battery power scales at 0.25 kW per kWh. A greedy
  bot reaches about 31 panels and 6 satellites after 10 sols instead of maxing out by sol 4.
- `DUEL_SPEED = 8`: the duel sandbox runs 8× faster than the room (5 sols in 2.5 minutes). Its
  scripted storms are drawn on the duel clock and tinted violet. Its sites' day/night does not
  match the globe shading at that speed.
- Parked units outside a dock trickle-charge at `UNIT_TRICKLE_KW` × sunlight, so a unit that runs
  dry is slow, not lost. Part 2's auto-recharge should still avoid that.
- Duel loadout: 4 panels, 1 satellite, 200 kWh at 50 %, 50 kW charger, starts at 08:00 local,
  7 arrivals per sol of 8-30 kWh with 8-16 h slack, two scripted storms (`DUEL_STORMS`).
- Naive loses by running the generator at 40 kW up to 60 % charge before sunrise, then curtailing
  solar, by charging vehicles at night, and by keeping satellites powered from fuel at a loss.
- Time limit `SOLVER_TIME_LIMIT_MS = 30` is a safety net. Lowering it to 8-10 ms made some seeds
  earn less than naive on a slow or busy machine.
- At the final settings, seeds 1, 2, 3, 7, 42 and 99 all pass the acceptance inequalities
  (lower equalized fuel, higher net credits, equal service, no unmet load). Only seed 42 is
  covered by pytest.

## Known gaps

- No auth: whoever knows a player id can take it over. Do not expose publicly as is.
- State is in memory; restarting the backend resets the game.
- At 0 credits the generator stops (credits can dip below 0 by at most one step of fuel).
- A full room frees only slots of disconnected players who own nothing; there are no names or kicks.
- One duel at a time per room. Everyone can see its settlements.
- The optimizer does not predict future vehicle arrivals or storms that have not formed.
- Units cannot dock at duel settlements; there is no unit-to-unit collision or pathfinding.
- The frontend has no automated tests and is not designed for touch or phones.
