"""Joint planning of wet-ground shots for two shooting units.

The planner picks one reflection group (survey cluster) and one camera axis,
chooses at most one take per exterior shot, splits the chosen shots between
the two units and assigns integer start minutes inside the ground access
windows.  It maximises the number of scheduled shots first and, for equal
counts, minimises the sum of the two units' within-group squared deviations
computed on the *raw* reflection readings (pitch, highlight, ripple and warm
ratio) - the scale the meter actually recorded, not the standardised
clustering features.

Only plain data structures are used here so the optimiser can be tested
without a database.
"""

from collections import defaultdict

FEATURES = ("pitch", "highlight", "ripple", "warm_ratio")
# Safety valve for pathological surveys: the branch and bound is exact on
# normal shoot days, but a day with dozens of merges could otherwise run
# unbounded.  When the budget is spent the best plan found so far is used.
SEARCH_NODES = 50_000


def _conflicts(left, right):
    return left["ground"] == right["ground"] or left["unit"] == right["unit"]


def _overlaps(job, start, other):
    return other["start"] < start + job["duration"] and start < other["finish"]


def _placements(job, placed, blockers):
    """Feasible start minutes for ``job`` given occupied intervals.

    Any feasible schedule can be left-shifted so that a job starts at its
    release minute or right after a conflicting occupied interval ends, so
    these candidates are sufficient for exactness.
    """
    candidates = {job["release"]}
    for other in placed:
        if _conflicts(job, other):
            candidates.add(other["finish"])
    for blocked in blockers:
        if _conflicts(job, blocked):
            candidates.add(blocked["finish"])
    return sorted(start for start in candidates if start >= job["release"])


def _fits(job, start, placed, blockers):
    if start > job["deadline"]:
        return False
    if any(_overlaps(job, start, other) for other in placed if _conflicts(job, other)):
        return False
    return not any(
        _overlaps(job, start, blocked) for blocked in blockers if _conflicts(job, blocked)
    )


def _schedule(jobs, blockers):
    """Return ``{take_id: start}`` for a feasible schedule, else ``None``.

    ``blockers`` are calls from other active sheets on the same day; they are
    immovable.  Two jobs may not overlap when they share a ground or a unit.
    """
    if not jobs:
        return {}
    order = sorted(jobs, key=lambda job: (job["deadline"], job["release"], job["take_id"]))
    dead = set()

    def walk(placed):
        if len(placed) == len(order):
            return True
        key = frozenset((entry["take_id"], entry["start"]) for entry in placed)
        if key in dead:
            return False
        used = {entry["take_id"] for entry in placed}
        for job in order:
            if job["take_id"] in used:
                continue
            for start in _placements(job, placed, blockers):
                if not _fits(job, start, placed, blockers):
                    continue
                placed.append({"take_id": job["take_id"], "start": start,
                               "finish": start + job["duration"],
                               "ground": job["ground"], "unit": job["unit"]})
                if walk(placed):
                    return True
                placed.pop()
        dead.add(key)
        return False

    placed = []
    if walk(placed):
        return {entry["take_id"]: entry["start"] for entry in placed}
    return None


def _unit_sse(sums, squares, count):
    if count == 0:
        return 0.0
    return sum(
        squares[index] - sums[index] ** 2 / count for index in range(len(FEATURES))
    )


def _link(plan):
    return tuple(
        (entry["unit"], tuple(sorted(
            (cue["take_id"], cue["shot"], cue["ground"],
             cue["start_minute"], cue["finish_minute"])
            for cue in entry["cues"]
        )))
        for entry in plan["units"]
    )


def _objective(plan):
    return (-plan["shot_count"], round(plan["sse"], 9), _link(plan))


def _plan_group(takes, units, blockers, cluster, axis):
    """Best plan inside one cluster/axis pair, or ``None``."""
    blocked_shots = {blocked["shot"] for blocked in blockers}
    per_shot = defaultdict(list)
    for take in takes:
        if take["shot"] in blocked_shots:
            continue
        if take["clear_by"] - take["estimated_minutes"] < take["earliest"]:
            continue
        per_shot[take["shot"]].append(take)
    shots = list(per_shot)
    if len(shots) < 4:
        return None
    shots.sort(key=lambda code: (
        min(take["clear_by"] for take in per_shot[code]), code
    ))

    sums = [[0.0] * len(FEATURES) for _ in units]
    squares = [[0.0] * len(FEATURES) for _ in units]
    counts = [0, 0]
    chosen = []
    best = None
    schedule_cache = {}
    budget = [SEARCH_NODES]

    def total_sse():
        return _unit_sse(sums[0], squares[0], counts[0]) + \
            _unit_sse(sums[1], squares[1], counts[1])

    def fingerprint():
        return frozenset((job["take_id"], job["unit_index"]) for job in chosen)

    def starts_for_chosen():
        key = fingerprint()
        if key not in schedule_cache:
            schedule_cache[key] = _schedule(chosen, blockers)
        return schedule_cache[key]

    def evaluate():
        nonlocal best
        if counts[0] < 2 or counts[1] < 2:
            return
        starts = starts_for_chosen()
        if starts is None:
            return
        total = total_sse()
        entries = []
        for unit_index, name in enumerate(units):
            cues = sorted(
                ({"take_id": job["take_id"], "shot": job["shot"],
                  "ground": job["ground"], "start_minute": starts[job["take_id"]],
                  "finish_minute": starts[job["take_id"]] + job["duration"]}
                 for job in chosen if job["unit_index"] == unit_index),
                key=lambda cue: (cue["start_minute"], cue["shot"]),
            )
            entries.append({
                "unit": name,
                "sse": _unit_sse(sums[unit_index], squares[unit_index],
                                 counts[unit_index]),
                "cues": cues,
            })
        candidate = {
            "cluster": cluster,
            "camera_axis": axis,
            "shot_count": len(chosen),
            "sse": total,
            "units": entries,
        }
        if best is None or _objective(candidate) < _objective(best):
            best = candidate

    def add(job):
        unit_index = job["unit_index"]
        counts[unit_index] += 1
        for index, feature in enumerate(FEATURES):
            sums[unit_index][index] += job[feature]
            squares[unit_index][index] += job[feature] ** 2
        chosen.append(job)

    def remove(job):
        unit_index = job["unit_index"]
        chosen.pop()
        counts[unit_index] -= 1
        for index, feature in enumerate(FEATURES):
            sums[unit_index][index] -= job[feature]
            squares[unit_index][index] -= job[feature] ** 2

    def walk(index):
        nonlocal best
        budget[0] -= 1
        if budget[0] < 0:
            return
        if index == len(shots):
            evaluate()
            return
        remaining = len(shots) - index
        if best is not None:
            if len(chosen) + remaining < best["shot_count"]:
                return
            # Adding a take can only raise a unit's squared deviation, so a
            # branch that cannot exceed the incumbent's shot count and is
            # already noisier can never win the tie-break.
            if len(chosen) + remaining <= best["shot_count"] and \
                    total_sse() > best["sse"] + 1e-9:
                return
        if counts[0] + remaining < 2 or counts[1] + remaining < 2:
            return
        # Try covering this shot first: a high incumbent in hand tightens the
        # shot-count bound for the rest of the search.
        for take in per_shot[shots[index]]:
            for unit_index in (0, 1):
                job = {
                    "take_id": take["id"],
                    "shot": take["shot"],
                    "ground": take["ground"],
                    "unit": units[unit_index],
                    "unit_index": unit_index,
                    "duration": take["estimated_minutes"],
                    "release": take["earliest"],
                    "deadline": take["clear_by"] - take["estimated_minutes"],
                    "pitch": take["pitch"],
                    "highlight": take["highlight"],
                    "ripple": take["ripple"],
                    "warm_ratio": take["warm_ratio"],
                }
                add(job)
                if starts_for_chosen() is not None:
                    walk(index + 1)
                remove(job)
        walk(index + 1)

    walk(0)
    return best


def _compare(left, right):
    return (
        -left["shot_count"], round(left["sse"], 9), left["cluster"], left["camera_axis"],
        _link(left),
    ) < (
        -right["shot_count"], round(right["sse"], 9), right["cluster"], right["camera_axis"],
        _link(right),
    )


def choose_plan(takes, units, blockers, cluster=None):
    """Best plan over the supplied takes, optionally pinned to one cluster."""
    if len(units) != 2 or units[0] == units[1]:
        raise ValueError("Exactly two distinct units are required")
    groups = defaultdict(list)
    for take in takes:
        if cluster is not None and take["cluster"] != cluster:
            continue
        groups[(take["cluster"], take["camera_axis"])].append(take)
    best = None
    for key in sorted(groups):
        candidate = _plan_group(groups[key], units, blockers, key[0], key[1])
        if candidate is None:
            continue
        if best is None or _compare(candidate, best):
            best = candidate
    return best
