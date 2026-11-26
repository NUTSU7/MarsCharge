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

- Click the planet to found your settlement.
- Build panels, upgrade battery and chargers, launch satellites (they earn credits while powered).
- Spawn units; click or shift-drag to select, right-click (or ctrl-click) to move. Units recharge
  when idle near your settlement.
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
