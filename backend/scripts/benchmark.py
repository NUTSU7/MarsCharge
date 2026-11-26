"""Headless Controller Duel: prints naive vs optimized and writes out/benchmark.{csv,json}."""
import argparse
import csv
import json
import logging
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import config  # noqa: E402
from app.energy.optimizer import warm_up  # noqa: E402
from app.energy.scenario import run_headless  # noqa: E402

ROWS = [
    ("fuel_credits", "Fuel credits"),
    ("equalized_fuel_credits", "Fuel, equalized reserves"),
    ("gen_starts", "Generator starts"),
    ("peak_gen_kw", "Peak generator kW"),
    ("throughput_kwh", "Battery throughput kWh"),
    ("wear_credits", "Wear credits"),
    ("unmet_kwh", "Unmet kWh"),
    ("blackout_hours", "Blackout hours"),
    ("service_pct", "Charging service %"),
    ("requests_met", "Requests met"),
    ("requests_missed", "Requests missed"),
    ("credits_earned", "Credits earned"),
    ("curtailed_kwh", "Curtailed kWh"),
    ("soc_kwh", "Final stored kWh"),
    ("net_credits", "Net credits"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sols", type=int, default=config.DUEL_SOLS)
    parser.add_argument("--seed", type=int, default=config.DUEL_SEED)
    parser.add_argument("--out", type=Path, default=ROOT / "out")
    args = parser.parse_args()

    logging.getLogger("marscharge").setLevel(logging.ERROR)  # timings are summarised below
    warm_up()
    runs = {name: run_headless(name, args.seed, args.sols) for name in ("naive", "optimized")}
    naive, opt = (runs[n].metrics.as_dict() for n in ("naive", "optimized"))

    print(f"Controller duel: {args.sols} sols, seed {args.seed}\n")
    print(f"{'metric':<26}{'naive':>12}{'optimized':>12}{'delta':>12}")
    table = []
    for key, label in ROWS:
        delta = opt[key] - naive[key]
        print(f"{label:<26}{naive[key]:>12.1f}{opt[key]:>12.1f}{delta:>+12.1f}")
        table.append([key, naive[key], opt[key], round(delta, 3)])
    times = np.array(runs["optimized"].solve_times_ms)
    solve = {"count": len(times), "mean": float(times.mean()),
             "p95": float(np.percentile(times, 95)), "max": float(times.max())}
    print("\noptimizer solve ms: mean {mean:.1f}, p95 {p95:.1f}, max {max:.1f} "
          "({count} dispatches)".format(**solve))

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "benchmark.csv", "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["metric", "naive", "optimized", "delta"])
        writer.writerows(table)
    (args.out / "benchmark.json").write_text(json.dumps(
        {"seed": args.seed, "sols": args.sols, "naive": naive, "optimized": opt,
         "solve_ms": solve}, indent=2))


if __name__ == "__main__":
    main()
