from .planner import compare, search


def problem():
    window = {"windows": [[0, 60]]}
    return {
        "festival": {
            "first_day": "2027-01-01",
            "last_day": "2027-01-01",
            "opens": 0,
            "closes": 60,
        },
        "events": [
            dict(window, id=i, audience=5, duration=30, speaker_id=1, equipment=1)
            for i in range(1, 3)
        ],
        "venues": {1: dict(window, capacity=50), 2: dict(window, capacity=10)},
        "resources": {1: window},
        "speakers": {1: window},
        "booked": {},
    }


def test_quality():
    runs = compare(problem())
    assert runs["runs"][0]["q"] == 90
    assert runs["best"]["q"] == 10
    assert [x["start"] for x in runs["best"]["assignments"]] == [0, 30]


def test_limits():
    p = problem()
    assert search(p, "first", 0)["limited"]
    p["events"][0]["audience"] = 51
    assert compare(p)["best"]["unplaced_events"] == [1]
    p["speakers"][1] = {"windows": [[31, 60]]}
    assert compare(p)["best"]["unplaced_events"] == [1, 2]


def test_scarcity():
    p = problem()
    p["events"][1]["windows"] = [[0, 30]]
    assert len(compare(p)["best"]["assignments"]) == 2
    p["events"][0]["windows"] = [[0, 30]]
    p["speakers"][2] = p["speakers"][1]
    p["events"][1]["speaker_id"] = 2
    assert len(compare(p)["best"]["unplaced_events"]) == 1
    p["resources"][2] = p["resources"][1]
    assert len(compare(p)["best"]["assignments"]) == 2
    p["events"][1]["speaker_id"] = 1
    assert len(compare(p)["best"]["assignments"]) == 1
