"""Run from the root of a distribution with backend.conflicts available."""

import csv
import json
import platform
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from backend.conflicts import audit

from backend.planner import compare


def problem(n, short):
    rng = random.Random(2027 + n)
    windows = [[600, 630 if short else 1140]]

    def items(count):
        return {i: {"windows": windows} for i in range(1, count + 1)}

    rooms = items(8)
    for i, size in enumerate([200, 150, 120, 100, 80, 60, 40, 25], 1):
        rooms[i]["capacity"] = size
    return {
        "festival": {
            "first_day": "2027-03-20",
            "last_day": "2027-03-20",
            "opens": 600,
            "closes": 1140,
        },
        "venues": rooms,
        "resources": items(5),
        "speakers": items(20),
        "booked": {},
        "events": [
            {
                "id": i,
                "status": "ACTIVE",
                "windows": windows,
                "audience": rng.randint(10, 95),
                "equipment": 1 if short else rng.randrange(2),
                "duration": 30 if short else rng.choice([20, 25, 30]),
                "speaker_id": 1 + (i - 1) % 20,
            }
            for i in range(1, n + 1)
        ],
    }


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    raw = []
    summary = []
    codes = [
        "event",
        "duplicate",
        "calendar",
        "duration",
        "event_window",
        "speaker_window",
        "venue_window",
        "capacity",
        "equipment",
        "resource_window",
        "venue",
        "resource",
        "speaker",
        "visitor",
    ]
    for n, short in [(20, False), (50, False), (100, False), (20, True)]:
        p = problem(n, short)
        times = []
        bases = []
        for repeat in range(3):
            start = time.perf_counter()
            result = compare(p)
            elapsed = (time.perf_counter() - start) * 1000
            times.append(elapsed)
            base = result["runs"][0]
            best = result["best"]
            bases.append(base["ms"])
            for r in result["runs"]:
                errors = audit(p, r["assignments"])
                r["errors"] = dict.fromkeys(codes, 0) | dict(
                    Counter(x["code"] for x in errors)
                )
                assert not errors and not r["limited"]
            same = set(base["unplaced_events"]) == set(best["unplaced_events"])
            if not short:
                assert same and not best["unplaced_events"]
            common = {x["event_id"] for x in base["assignments"]} & {
                x["event_id"] for x in best["assignments"]
            }

            def subset(plan, p=p, common=common):
                return sum(
                    p["venues"][x["venue_id"]]["capacity"]
                    - p["events"][x["event_id"] - 1]["audience"]
                    for x in plan["assignments"]
                    if x["event_id"] in common
                )

            shared_delta = subset(base) - subset(best)
            raw.append(
                {
                    "n": n,
                    "short": short,
                    "repeat": repeat,
                    "ms": elapsed,
                    "problem": p,
                    "result": result,
                }
            )
        count = len(best["assignments"])
        summary.append(
            dict(
                n=n,
                short=short,
                base_ms=round(statistics.median(bases), 3),
                total_ms=round(statistics.median(times), 3),
                placed=count,
                missing=n - count,
                percent=100 * count / n,
                base=base["q"],
                best=best["q"],
                delta=base["q"] - best["q"] if same else None,
                common=len(common),
                shared_delta=shared_delta,
                **best["errors"],
            )
        )
    (out / "raw.json").write_text(
        json.dumps(
            {
                "system": platform.platform(),
                "cpu": platform.machine(),
                "python": sys.version,
                "seed": "2027+n",
                "seconds_per_run": 2,
                "runs": raw,
            },
            ensure_ascii=False,
        )
    )
    with (out / "summary.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=summary[0])
        writer.writeheader()
        writer.writerows(summary)
    for key, first, last, title in [
        ("time", "base_ms", "total_ms", "Медиана времени, мс"),
        ("quality", "base", "best", "Избыточная вместимость Q, мест"),
    ]:
        fig, ax = plt.subplots(figsize=(7, 3.6), layout="constrained")
        for j, (field, label) in enumerate(
            [(first, "First Fit"), (last, "Три прохода")]
        ):
            bars = ax.bar(
                [i + 0.36 * j for i in range(3)],
                [x[field] for x in summary[:3]],
                0.35,
                label=label,
                color=["#8997b8", "#4824de"][j],
            )
            ax.bar_label(bars, padding=2)
        ax.set_xticks([0.18, 1.18, 2.18], ["20", "50", "100"])
        ax.set_xlabel("Число событий")
        ax.set_title(title)
        ax.spines[["top", "right"]].set_visible(False)
        ax.margins(y=0.2)
        ax.legend()
        for ext in ("svg", "png"):
            fig.savefig(out / f"{key}.{ext}", dpi=150)
        plt.close(fig)


if __name__ == "__main__":
    run(Path("data/results"))
