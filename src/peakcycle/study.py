"""Compare six hourly alignments against the same ten-minute energy trace."""

import argparse
import csv
import json
from datetime import timedelta
from pathlib import Path

from .data import load
from .model import Cycle, InsufficientCharge, PowerLimit

POWER_W = 5000
TARGET_W = 2500


def hourly_means(fine, offset):
    """Rotate the periodic trace and partition into disjoint groups of six."""
    if not fine or len(fine) % 6 or type(offset) is not int or not 0 <= offset < 6:
        raise ValueError("expected whole hours and a shift of zero to five slots")
    rotated = fine[offset:] + fine[:offset]
    totals = [sum(rotated[i:i+6]) for i in range(0, len(fine), 6)]
    if any(total % 6 for total in totals):
        raise ValueError("hourly means must be integral watts")
    return tuple(total // 6 for total in totals)


def describe(cycle, reference, origin):
    plan = cycle.plan(TARGET_W)
    cycle.replay(plan)
    start, length = plan.critical_window
    budget = plan.capacity_wh
    best = reference.lowest_cap(budget)
    reference.replay(best)
    return {
        "peak_w": max(cycle.load_w),
        "capacity_wh": round(float(budget), 3),
        "capacity_wh_exact": str(budget),
        "binding_start": (origin + timedelta(minutes=start * cycle.minutes)).isoformat(),
        "binding_minutes": length * cycle.minutes,
        "best_ten_minute_cap_w": best.cap_w,
    }


def sweep(cycles, output):
    with output.open("w", encoding="utf-8", newline="") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(["cap_w", "ten_min_wh", *(f"hour_{m:02d}_wh" for m in range(0, 60, 10))])
        for cap in range(1000, 6501, 100):
            row = [cap]
            for cycle in cycles:
                try:
                    required = cycle.plan(cap).capacity_wh
                    row.append(f"{float(required):.3f}")
                except PowerLimit:
                    row.append("power")
                except InsufficientCharge:
                    row.append("balance")
            writer.writerow(row)


def run(path, output):
    origin, watts, clock_hours = load(path)
    fine = Cycle(watts, 10, POWER_W, POWER_W)
    hourly = [Cycle(hourly_means(watts, i), 60, POWER_W, POWER_W) for i in range(6)]
    if hourly[0].load_w != clock_hours or any(sum(c.load_w) != sum(clock_hours) for c in hourly):
        raise ArithmeticError("hour alignment changed energy")
    summary = {
        "hours": len(clock_hours),
        "total_wh": sum(clock_hours),
        "target_w": TARGET_W,
        "converter_w_each_way": POWER_W,
        "one_way_efficiency": str(fine.efficiency),
        "ten_minute": describe(fine, fine, origin),
        "hourly": [
            {"offset_minutes": i * 10, **describe(c, fine, origin + timedelta(minutes=10*i))}
            for i, c in enumerate(hourly)
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    sweep([fine, *hourly], output / "frontier.csv")
    from .figure import draw
    draw(fine, origin, summary, output / "alignment.png")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/appliances.csv"))
    parser.add_argument("--output", type=Path, default=Path("results"))
    args = parser.parse_args()
    data = run(args.input, args.output)
    print("Resolution    Usable Wh    Best peak on 10-min data")
    for label, row in [("10 min", data["ten_minute"])] + [
        (f"Hour +{item['offset_minutes']:02d}", item) for item in data["hourly"]
    ]:
        print(f"{label:10} {row['capacity_wh']:12.3f} {row['best_ten_minute_cap_w']:14d} W")


if __name__ == "__main__":
    main()
