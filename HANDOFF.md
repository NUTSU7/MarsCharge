# Handoff: Part 1 → Part 2

## Host-controlled simulation speed (2026-11-27)

The top bar now has a host-only 0.25×–4× Game speed slider, in 0.25 increments, available in
lobby and active matches. All viewers receive the selected speed, with editing disabled for
non-hosts. `set_game_speed` is server-validated and restart restores 1×. New config constants
define its bounds/default; welcome and snapshot schemas expose them/current speed.

GameRoom tracks wall ticks separately from simulation ticks. Each wall tick adds the speed
to a fractional budget and runs fixed 0.1-second simulation steps, preserving combat cooldowns,
movement, docking, charge deadlines, energy dispatch, storms and solar time at every multiplier.
Duel keeps its configured relative multiplier. Client animations scale their time too. Audio
playback and network rates remain real-time; sound-history TTL explicitly uses wall time.
TopBar measures its wrapped height so extra controls cannot overlap base cards or HUD panels.

Validation: 54 server tests pass, including equal-state comparisons at 0.25×/2×/4×, shared speed,
host handoff/permissions, invalid values, no time jumps, restart and audio wall-time retention.
Production frontend and Docker builds pass. Two browser tabs confirmed a host change to 3×
appears on the disabled guest slider; no console warnings/errors occurred. Test tabs were closed
without resetting the user's room.

## Sound effects and base-card update (2026-11-27)

All 16 audio files supplied in the user's sounds folder are copied into `frontend/public/sounds/`
(4,600,401 bytes, no Downloads dependency). Web Audio preloads/decodes after user interaction,
with separate effects/music gain buses and persisted 0–100% sliders under Sound settings.
Music itself is intentionally not included. Satellite launch has a 1/3 per-clip gain multiplier;
win_game starts at offset 3 seconds and plays the remainder without modifying the source file.
The base cards now show satellite and solar-panel counts instead of shared credits.

The server emits sequenced owner/vision-filtered audio events for successful actions, weapon and
turret fire, hits, destruction, victory and defeat. Enemy disappearance under fog is not treated as
death. Per-viewer counters prevent hidden event-count leaks. Clients deduplicate snapshots,
discard reconnect/round baselines, throttle repeated effects, limit simultaneous voices, and stop
playback on hidden tabs/restart/unmount. Defeat is announced once, including early elimination.

Validation: 48 backend tests pass; 3 frontend audio tests pass (gain/offset, dedup/reconnect/rounds,
mute/background/cooldown and persisted settings). Production TypeScript/Vite and Docker builds
pass. Browser checks confirm independent slider values survive reload, launch/build/purchase
actions update the base card to 2 satellites / 5 panels, and no console errors/warnings appear.

## GLTF models and distant planets (2026-11-27)

Room capacity is now four players with four stable colour assignments. Original self-contained
GLTF assets copied from the user's `thingies` folder live in `frontend/public/models/` (21 files,
12,791,514 bytes including embedded textures/buffers). No external resource URIs were found.
Pioneer uses Rover_1; bases use Base_Large; infantry, tank and drone use Astronaut, Mech and
Spaceship variants. Blue/green/yellow/purple map to Finn/Barbara/Fernando/Rae respectively.
Models are normalized onto the spherical surface, retain their materials, and have permanent
team rings plus white selection rings. SkeletonUtils clones keep rigs independent; idle/run
animations switch with movement. Templates are cached; instance mixers and shared model GPU
resources are released at the appropriate lifecycle boundaries.

All seven supplied Planet variants are decorative distant worlds, with slow rotation, separate
from Mars, fog, combat and picking. They are easiest to see when orbiting or zooming out.

Validation: 45 pytest cases pass, including the revised four-player capacity and idle-slot tests;
production TypeScript/Vite and Docker builds pass. Browser checks cover Base_Large, Rover,
astronaut, mech, spaceship, movement, background planets, reconnect and host restart cleanup.
No browser errors or warnings occurred during those checks. README documents asset provenance
and mappings; no original licence file was present in the supplied folder.

## Host restart (2026-11-27)

The host can restart during play from the top bar or after victory from the results overlay.
`restart_match` returns connected players to the lobby, preserving their identities and sockets;
all world, economy, exploration, results, landing choices and duel state is reset. Old queued
commands are discarded. A new `lobby.round_id` tells clients to clear selections and focus state.
Host rights follow the first connected named player, so a remaining player can restart if the
previous host disconnects. New landings and Start are required; no backend restart is necessary.
Validation: 45 pytest cases pass, including active/finished restart, non-host rejection, queue
discard, player identity preservation, starting a second match, and host handoff on disconnect.
Production TypeScript/Vite and both Docker builds pass.

## Base hotkeys and unit endurance (2026-11-27)

Keys 1–9 select own non-duel bases in card order, focus the camera and clear unit selection.
Cards show the shortcut number. Text/number inputs, editable elements, key repeats and modified
shortcuts are ignored. Unit capacities and full-charge ranges are multiplied by 2.5 while movement
energy per km stays unchanged: infantry 25 kWh, drone 37.5 kWh, tank 100 kWh, Pioneer 150 kWh.
Pioneer speed is doubled again, from 360 to 720 km per game-hour. Charging power is unchanged.
All 42 tests and production Docker/TypeScript builds pass. Browser verification covered selecting
two actual bases with 1 and 2, unchanged selection while typing a digit in the seed input, and
the Pioneer's 150 kWh battery. The test match was cleared afterward.

## Balance and spectator update (2026-11-27)

Units now move at 3× original speed (infantry 450, drone 1200, tank 660, Pioneer 360 km/h).
Satellite income is 27 credits/game-hour and economic victory requires 25,000 lifetime credits.
Eliminated participants receive the full ground view and fully visible fog grid; active players
retain server filtering. Own bases have selectable cards at the upper left (storage, demand, HP,
shared player credits, per-base income). The scene includes a glowing Sun on the illumination
direction; the Sun button frames Mars and Sun together, and base cards restore close views.

Verification: 42 pytest cases pass, production TypeScript/Vite and Docker builds pass. Browser
checks confirm base cards and 27 cr/h income. Updated 5-sol seed-42 duel: naive/optimized fuel
1110.9/547.4 credits, net credits 2092.7/2588.5; both 100% service, 33/0 requests met/missed,
zero unmet load and blackouts. Solve mean 11.8 ms, p95 20.9 ms, max 35.8 ms. Historical benchmark
tables below predate this tuning; generator-powered satellites are now profitable.

## Part 2 implementation (2026-11-26)

Core Part 2 is implemented on top of the existing backend work: counter combat and shot batteries,
blackout-independent turrets, reachable automatic recharge with manual override, server-side fog,
last-seen ghosts and globe fog shading, a named five-player host lobby with separated landings and
ID reconnects, Pioneer colonies, conquest/economic victory, and the energy-metrics result overlay.
The Part 1 energy controller and isolated duel remain intact. Optional bot, Earth benchmark, and
PyBaMM stretch validation are not implemented.

Verification on Docker Desktop (linux/amd64): production frontend TypeScript/Vite build and both
Docker images pass. `pytest -q`: **40 passed** (one upstream Starlette/httpx deprecation warning).
The original gameplay assertions now enter through the named lobby and host Start workflow;
new coverage includes exact snapshot filtering, remembered/destroyed sites, disconnected exploration,
all three damage counters, cooldown and shot energy, target selection and dead-request cleanup,
turrets without power, recharge reachability/manual override, Pioneer loadout/spacing, both victories,
and two simultaneous WebSocket clients plus reconnect. Browser checks cover two distinct players,
host Start, separate fog areas, turret construction, Pioneer movement and colony founding, and
reconnect preserving the colony. A separate disposable room with a reduced economic threshold
verified the winner overlay and metrics table; production remains at 5,000 credits.

Actual 5-sol, seed-42 benchmark rerun:

| metric | naive | optimized |
|---|---:|---:|
| Fuel credits | 1110.9 | 57.7 |
| Fuel, equalized reserves | 1099.6 | 132.7 |
| Battery throughput kWh | 1847.1 | 1475.0 |
| Wear credits | 36.9 | 29.5 |
| Unmet kWh / blackout hours | 0 / 0 | 0 / 0 |
| Charging service | 100% | 100% |
| Requests met / missed | 33 / 0 | 33 / 0 |
| Credits earned | 1076.4 | 652.9 |
| Net credits | -60.1 | 490.7 |

Optimizer mean 9.1 ms, p95 17.0 ms, max 23.1 ms (153 dispatches). Solver limits can cause small
run-to-run differences, as described below. The existing acceptance criterion is higher net credits,
not higher gross income.

The room admits only reconnects after Start. The host transfers to the first connected named
player while in the lobby. A fresh match requires restarting the backend; there is no rematch
command. Solo play uses economic victory; no opponent bot is provided. No authentication or
persistent storage has been added. The historical Part 1 notes below describe the prior handoff;
use README and docs/protocol.md for current play and wire behaviour.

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
