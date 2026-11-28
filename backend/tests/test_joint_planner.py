"""Unit tests for the two-unit joint planner and plan revalidation."""

import itertools
import random

import pytest

from domain.joint_planner import choose_plan
from domain.joint_plans import _plan_still_fits


def take(id, shot, ground, *, pitch=20.0, highlight=0.2, ripple=0.1,
         warm_ratio=0.25, duration=10, earliest=0, clear_by=600,
         cluster=1, axis="upstreet"):
    return {
        "id": id, "shot": shot, "ground": ground, "pitch": pitch,
        "highlight": highlight, "ripple": ripple, "warm_ratio": warm_ratio,
        "estimated_minutes": duration, "earliest": earliest,
        "clear_by": clear_by, "cluster": cluster, "camera_axis": axis,
    }


def brute_force_count(takes, units):
    """Best shot count by enumerating every take/unit split (no timing)."""
    best = 0
    groups = {}
    for row in takes:
        groups.setdefault((row["cluster"], row["camera_axis"]), []).append(row)
    for rows in groups.values():
        shots = sorted({row["shot"] for row in rows})
        for choices in itertools.product(
            *([None] + [row for row in rows if row["shot"] == shot] for shot in shots)
        ):
            picked = [row for row in choices if row is not None]
            if len(picked) < 4:
                continue
            for assignment in itertools.product((0, 1), repeat=len(picked)):
                if assignment.count(0) < 2 or assignment.count(1) < 2:
                    continue
                best = max(best, len(picked))
    return best or None


def test_every_shot_scheduled_exactly_once():
    takes = [take(index, f"s{index}", "g1" if index % 2 else "g2")
             for index in range(1, 5)]
    plan = choose_plan(takes, ["U", "V"], [])
    assert plan["shot_count"] == 4
    shots = [cue["shot"] for entry in plan["units"] for cue in entry["cues"]]
    assert sorted(shots) == ["s1", "s2", "s3", "s4"]
    for entry in plan["units"]:
        assert len(entry["cues"]) >= 2
        starts = [cue["start_minute"] for cue in entry["cues"]]
        assert starts == sorted(starts)
        assert all(
            left["finish_minute"] <= right["start_minute"]
            for left, right in zip(entry["cues"], entry["cues"][1:])
        )


def test_two_units_do_not_overlap_on_one_ground():
    takes = [
        take(1, "s1", "corner"), take(2, "s2", "corner"),
        take(3, "s3", "brick"), take(4, "s4", "brick"),
    ]
    plan = choose_plan(takes, ["U", "V"], [])
    for ground in ("corner", "brick"):
        windows = sorted(
            (cue["start_minute"], cue["finish_minute"])
            for entry in plan["units"] for cue in entry["cues"]
            if cue["ground"] == ground
        )
        for left, right in zip(windows, windows[1:]):
            assert left[1] <= right[0]


def test_requires_two_shots_per_unit():
    takes = [take(1, "s1", "g1"), take(2, "s1", "g1"), take(3, "s1", "g1")]
    assert choose_plan(takes, ["U", "V"], []) is None


def test_picks_the_most_shots_before_deviation():
    takes = [
        take(1, "s1", "g1", pitch=20.0), take(2, "s2", "g1", pitch=20.1),
        take(3, "s3", "g2", pitch=20.2), take(4, "s4", "g2", pitch=20.3),
        take(5, "s5", "g3", pitch=80.0),
    ]
    plan = choose_plan(takes, ["U", "V"], [])
    assert plan["shot_count"] == 5


def test_prefers_closest_take_when_counts_tie():
    takes = [
        take(1, "s1", "g1", pitch=20.0), take(2, "s2", "g1", pitch=20.1),
        take(3, "s3", "g2", pitch=20.2),
        take(5, "s4", "g2", pitch=85.0),
        take(6, "s4", "g2", pitch=20.3),
    ]
    plan = choose_plan(takes, ["U", "V"], [])
    chosen = {cue["take_id"] for entry in plan["units"] for cue in entry["cues"]}
    # Both s4 takes keep the shot count at four, so the reading closest to
    # the rest of the group wins.
    assert chosen == {1, 2, 3, 6}


def test_sse_matches_two_unit_within_group_squares():
    takes = [
        take(1, "s1", "g1", pitch=10, highlight=0.1, ripple=0.2, warm_ratio=0.3),
        take(2, "s2", "g1", pitch=20, highlight=0.2, ripple=0.3, warm_ratio=0.4),
        take(3, "s3", "g2", pitch=30, highlight=0.3, ripple=0.4, warm_ratio=0.5),
        take(4, "s4", "g2", pitch=40, highlight=0.4, ripple=0.5, warm_ratio=0.6),
    ]
    plan = choose_plan(takes, ["U", "V"], [])
    expected = 0.0
    for entry in plan["units"]:
        members = [
            next(row for row in takes if row["id"] == cue["take_id"])
            for cue in entry["cues"]
        ]
        for feature in ("pitch", "highlight", "ripple", "warm_ratio"):
            values = [row[feature] for row in members]
            mean = sum(values) / len(values)
            expected += sum((value - mean) ** 2 for value in values)
    assert plan["sse"] == pytest.approx(expected, abs=1e-9)


def test_camera_axis_is_not_mixed():
    takes = [
        take(1, "s1", "g1", axis="upstreet"),
        take(2, "s2", "g1", axis="upstreet"),
        take(3, "s3", "g2", axis="downstreet"),
        take(5, "s5", "g2", axis="upstreet"),
        take(6, "s6", "g1", axis="upstreet"),
    ]
    plan = choose_plan(takes, ["U", "V"], [])
    assert plan["camera_axis"] == "upstreet"
    chosen = {cue["shot"] for entry in plan["units"] for cue in entry["cues"]}
    assert "s3" not in chosen


def test_existing_call_blocks_its_shot():
    takes = [take(index, f"s{index}", "g1" if index % 2 else "g2")
             for index in range(1, 5)]
    blockers = [{"unit": "other", "sheet_id": 1, "shot": "s1",
                 "ground": "g1", "start": 0, "finish": 600}]
    assert choose_plan(takes, ["U", "V"], blockers) is None


def test_respects_shortened_access_window():
    takes = [
        take(1, "s1", "g1", duration=20, earliest=0, clear_by=20),
        take(2, "s2", "g1", duration=20, earliest=0, clear_by=20),
        take(3, "s3", "g2", duration=20, earliest=0, clear_by=20),
        take(4, "s4", "g2", duration=20, earliest=0, clear_by=20),
    ]
    assert choose_plan(takes, ["U", "V"], []) is None


def test_plan_still_fits_detects_ground_takeover():
    takes = [take(index, f"s{index}", "g1" if index % 2 else "g2")
             for index in range(1, 5)]
    plan = choose_plan(takes, ["U", "V"], [])
    assert _plan_still_fits(plan, takes, [])
    blocked = plan["units"][0]["cues"][0]
    blockers = [{"unit": "other", "sheet_id": 9, "shot": "s9",
                 "ground": blocked["ground"], "start": blocked["start_minute"],
                 "finish": blocked["finish_minute"]}]
    assert not _plan_still_fits(plan, takes, blockers)


def test_plan_still_fits_detects_window_shortening():
    takes = [
        take(1, "s1", "g1", duration=20), take(2, "s2", "g1", duration=20),
        take(3, "s3", "g2", duration=20), take(4, "s4", "g2", duration=20),
    ]
    plan = choose_plan(takes, ["U", "V"], [])
    blocked = plan["units"][0]["cues"][0]
    tightened = [
        {**row, "clear_by": blocked["start_minute"]}
        if row["id"] == blocked["take_id"] else row
        for row in takes
    ]
    assert not _plan_still_fits(plan, tightened, [])


def test_plan_still_fits_rejects_changed_take_set():
    takes = [
        take(1, "s1", "g1", duration=20), take(2, "s2", "g1", duration=20),
        take(3, "s3", "g2", duration=20), take(4, "s4", "g2", duration=20),
    ]
    plan = choose_plan(takes, ["U", "V"], [])
    assert not _plan_still_fits(plan, takes[:3], [])


def test_random_small_cases_are_optimal():
    random.seed(11)
    for _ in range(15):
        takes = []
        for shot in range(4):
            for k in range(2):
                takes.append(take(
                    shot * 2 + k + 1, f"s{shot}", f"g{shot % 2}",
                    pitch=random.uniform(10, 60),
                    highlight=random.uniform(0.1, 0.9),
                    ripple=random.uniform(0.1, 0.9),
                    warm_ratio=random.uniform(0.1, 0.9),
                ))
        plan = choose_plan(takes, ["U", "V"], [])
        assert plan["shot_count"] == brute_force_count(takes, ["U", "V"])
