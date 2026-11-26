# MarsCharge

A hackathon RTS on a 3D Mars globe. Its core is the energy controller: a rolling-horizon
OR-Tools dispatcher that beats a reactive "naive" controller on fuel.

## Run

```bash
docker compose up --build
```

Open <http://localhost:8080> (health check: `/api/health`).

Hot reload (game at <http://localhost:5173>):

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

## Play

- Enter a commander name, then click the planet to choose a landing site. The host starts
  the room once every connected commander has chosen a site (650 km separation).
- Up to five players share the room. Use another browser/incognito window for another player,
  or separate `?player=alpha` and `?player=beta` URLs. Reopen the same URL to reconnect.
- Your settlements and units reveal terrain. Explored terrain dims outside current sight;
  enemy settlements remain as grey last-seen markers. Storms and orbiting satellites are public.
- Build panels, upgrade battery and chargers, launch satellites (they earn credits while powered).
- Spawn units; click or shift-drag to select, right-click (or ctrl-click) to move. Units recharge
  when idle near your settlement. At 20% battery they return to a reachable friendly charger.
  A manual move overrides automatic return until the unit docks once.
- Units auto-fire at nearby enemies, spending battery per shot. Infantry counter drones,
  drones counter tanks, and tanks counter infantry (1.75× damage). Build turrets to defend
  even through blackouts.
- Move a Pioneer away from existing settlements, stop it, select it, and click **Found colony**.
  It is consumed to create a colony with one panel, 50 kWh storage, a charger, and no generator
  or satellite.
- Win by having the last surviving settlement owner (multiplayer), or by earning 25,000 lifetime
  credits. Results show each commander's energy metrics, including destroyed settlements.
  The host can use **Restart match** in the top bar during play or on the results screen to
  return everyone to a fresh lobby. Names, colours and connections are kept; landing choices,
  credits, entities, exploration, storms and the duel reset. Players choose new sites, then the
  host presses Start. If the host disconnects, the next connected commander becomes host.
- Eliminated players see the whole map as spectators. Active players retain fog of war.
- Units move at 3× the original speed; each powered satellite earns 27 credits per game-hour.
- Your bases appear as selectable cards at the upper left, showing battery, load, HP, shared
  credits and individual income. Click a card to focus the base and open its build panel.
  Keys **1–9** select bases in card order; shortcuts are ignored while typing in inputs.
- Unit batteries and full-charge driving ranges are 2.5× larger. Pioneer speed is now
  720 km per game-hour (another 2× increase); other units retain their previous speeds.
- The Sun is visible in the sky and follows the server's lighting direction. **☀ Sun** zooms
  out to show both Mars and the Sun; click a base card to return to its close view.
- **Controller Duel** (top right) runs two identical settlements, naive vs optimized, through the
  same arrivals and dust storms for 5 sols. It runs 8× faster than the main game (about
  2.5 minutes); its storms are tinted violet and affect only the duel.

## Test and benchmark

```bash
docker compose exec backend pytest -q
```

```bash
docker compose exec backend python scripts/benchmark.py --sols 5 --seed 42
```

## Mars texture

`frontend/public/textures/mars.jpg` is the 3840 × 1920 rendition of
[Mars Viking MDIM21 ClrMosaic 1km](https://commons.wikimedia.org/wiki/File:Mars_Viking_MDIM21_ClrMosaic_1km.jpg)
(Wikimedia Commons). Credit: NASA / Jet Propulsion Lab / USGS. Public domain
([PD Mark 1.0](https://creativecommons.org/publicdomain/mark/1.0/)). It is equirectangular with
0° longitude at the centre. If the file is missing, the browser generates a placeholder map.

## Docs

- [HANDOFF.md](HANDOFF.md): status, results, extension points, tuning notes
- [docs/protocol.md](docs/protocol.md): commands and snapshot schema
