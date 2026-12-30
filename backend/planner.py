"""All times are integer minutes since local midnight of day one."""

from datetime import date
from time import perf_counter


def calendar(f):
    days = (
        date.fromisoformat(f["last_day"]) - date.fromisoformat(f["first_day"])
    ).days + 1
    if not 1 <= days <= 365:
        raise ValueError("Фестиваль должен длиться от 1 до 365 дней")
    return [(1440 * i + f["opens"], 1440 * i + f["closes"]) for i in range(days)]


def intersect(left, right):
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = left[i]
        c, d = right[j]
        if max(a, c) < min(b, d):
            yield max(a, c), min(b, d)
        if b <= d:
            i += 1
        else:
            j += 1


def search(p, mode, seconds=2):
    started = perf_counter()
    result = []
    quality = 0
    busy = {}
    options = {}
    timed_out = False

    def guard():
        if perf_counter() - started > seconds:
            raise TimeoutError

    def keys(e, v, r):
        return (
            [("speaker", e["speaker_id"]), ("venue", v)]
            + ([("resource", r)] if r else [])
            + [("visitor", u) for u in p["booked"].get(e["id"], [])]
        )

    try:
        days = calendar(p["festival"])
        for e in p["events"]:
            eid = e["id"]
            choices = options[eid] = []
            common = list(intersect(days, e["windows"]))
            common = list(intersect(common, p["speakers"][e["speaker_id"]]["windows"]))
            for v, room in p["venues"].items():
                guard()
                if room["capacity"] < max(e["audience"], len(p["booked"].get(eid, []))):
                    continue
                windows = list(intersect(common, room["windows"]))
                for r in p["resources"] if e["equipment"] else [None]:
                    guard()
                    for a, b in (
                        intersect(windows, p["resources"][r]["windows"])
                        if r
                        else windows
                    ):
                        if b - a >= e["duration"]:
                            if len(choices) >= 20000:
                                raise TimeoutError
                            choices.append(
                                (a, b, v, r, room["capacity"] - e["audience"])
                            )

        def priority(e):
            if mode == "first":
                return (e["id"],)
            n = sum(b - a - e["duration"] + 1 for a, b, *_ in options[e["id"]])
            return (
                (n, -e["audience"], -e["duration"], e["id"])
                if mode == "scarce"
                else (-e["audience"], -e["duration"], n, e["id"])
            )

        for e in sorted(p["events"], key=priority):
            best = None
            for a, b, v, r, waste in options[e["id"]]:
                guard()
                occupied = sorted(
                    interval for k in keys(e, v, r) for interval in busy.get(k, [])
                )
                for start, end in occupied:
                    if a + e["duration"] <= start:
                        break
                    a = max(a, end)
                if a + e["duration"] > b:
                    continue
                rank = (a, v, r) if mode == "first" else (waste, a, v, r)
                if best is None or rank < best[0]:
                    best = (rank, a, v, r, waste)
            if best:
                _, a, v, r, waste = best
                end = a + e["duration"]
                for k in keys(e, v, r):
                    busy.setdefault(k, []).append((a, end))
                quality += waste
                result.append(
                    {
                        "event_id": e["id"],
                        "start": a,
                        "end": end,
                        "venue_id": v,
                        "resource_id": r,
                    }
                )
    except TimeoutError:
        timed_out = True
    placed = {s["event_id"] for s in result}
    return {
        "mode": mode,
        "assignments": result,
        "unplaced_events": [e["id"] for e in p["events"] if e["id"] not in placed],
        "q": quality,
        "limited": timed_out,
        "ms": (perf_counter() - started) * 1000,
    }


def compare(problem):
    runs = [search(problem, m) for m in ("first", "scarce", "large")]
    return {
        "runs": runs,
        "best": min(runs, key=lambda r: (len(r["unplaced_events"]), r["q"])),
    }
