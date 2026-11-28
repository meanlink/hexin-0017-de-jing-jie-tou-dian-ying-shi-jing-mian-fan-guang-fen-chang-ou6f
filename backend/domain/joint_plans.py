"""Persistence, validation and signing of two-unit joint call sheets."""

from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.call_input import Cue, Sheet
from domain.call_sheets import get_sheet, insert_sheet
from domain.continuity_rules import cue_rows
from domain.day_locks import location_schedule, meter_day
from domain.ground_conflicts import check_overlaps
from domain.joint_planner import choose_plan
from domain.reflections import cutoff
from domain.surveys import get


def _takes(conn, survey_id):
    return conn.execute(
        """SELECT t.id, t.shot, t.ground, t.pitch, t.highlight, t.ripple, t.warm_ratio,
                  m.cluster, s.camera_axis, s.estimated_minutes, g.earliest, g.clear_by
           FROM survey_members m
           JOIN reflection_takes t ON t.id=m.take_id
           JOIN exterior_shots s ON s.code=t.shot
           JOIN wet_grounds g ON g.code=t.ground
           WHERE m.survey_id=%s
           ORDER BY t.id""",
        (survey_id,),
    ).fetchall()


def _blockers(conn, day):
    return conn.execute(
        """SELECT s.unit, c.sheet_id, c.shot, c.ground, c.start_minute AS start,
                  c.finish_minute AS finish
           FROM surface_calls c JOIN call_sheets s ON s.id=c.sheet_id
           WHERE s.shoot_day=%s AND s.cancelled_at IS NULL
           ORDER BY c.sheet_id, c.start_minute""",
        (day,),
    ).fetchall()


def render(row):
    plan = row["plan"]
    calls = [
        {"unit": entry["unit"], **cue}
        for entry in plan["units"] for cue in entry["cues"]
    ]
    return {
        "id": row["id"],
        "survey_id": row["survey_id"],
        "shoot_day": row["shoot_day"],
        "status": row["status"],
        "unit_a": row["unit_a"],
        "unit_b": row["unit_b"],
        "cluster": plan["cluster"],
        "camera_axis": plan["camera_axis"],
        "shot_count": plan["shot_count"],
        "sse": plan["sse"],
        "units": plan["units"],
        "calls": calls,
        "sheet_a_id": row["sheet_a_id"],
        "sheet_b_id": row["sheet_b_id"],
        "superseded_by": row["superseded_by"],
        "created_at": row["created_at"],
        "signed_at": row["signed_at"],
    }


def _row(conn, plan_id, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = conn.execute(
        f"SELECT * FROM joint_plans WHERE id=%s{suffix}", (plan_id,)
    ).fetchone()
    if row is None:
        raise DomainError(404, "Joint plan not found")
    return row


def _store(conn, survey, units, plan, requested_cluster):
    return conn.execute(
        """INSERT INTO joint_plans
               (survey_id,shoot_day,cluster,camera_axis,unit_a,unit_b,
                requested_cluster,plan)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (survey["id"], survey["shoot_day"], plan["cluster"], plan["camera_axis"],
         units[0], units[1], requested_cluster, Jsonb(plan)),
    ).fetchone()["id"]


def _plan_now(conn, survey, units, requested_cluster):
    return choose_plan(
        _takes(conn, survey["id"]), units, _blockers(conn, survey["shoot_day"]),
        cluster=requested_cluster,
    )


def create(conn, survey_id, units, requested_cluster):
    location_schedule(conn)
    survey = get(conn, survey_id)
    meter_day(conn, survey["shoot_day"])
    if cutoff(conn, survey["shoot_day"]) != survey["cutoff"]:
        raise DomainError(409, "New meter takes require resurveying this shoot day")
    plan = _plan_now(conn, survey, units, requested_cluster)
    if plan is None:
        raise DomainError(409, "No feasible two-unit plan lets each unit cover two shots")
    plan_id = _store(conn, survey, units, plan, requested_cluster)
    return render(_row(conn, plan_id))


def detail(conn, plan_id):
    return render(_row(conn, plan_id))


def _overlaps(left, right):
    return left["start_minute"] < right["finish_minute"] and \
        right["start_minute"] < left["finish_minute"]


def _plan_still_fits(plan, takes, blockers):
    """Whether the stored plan can still be signed unchanged.

    It stops fitting when a shot it uses has fallen into another active call
    sheet, when one of its calls now overlaps another unit's booking on the
    same ground, or when a ground's access window was shortened so that a
    call no longer fits.  Two takes of one plan also may not share a ground
    or a unit at overlapping minutes.
    """
    current = {take["id"]: take for take in takes}
    blocked_shots = {blocked["shot"] for blocked in blockers}
    cues = []
    for entry in plan["units"]:
        if len(entry["cues"]) < 2:
            return False
        for cue in entry["cues"]:
            take = current.get(cue["take_id"])
            if take is None:
                return False
            if take["shot"] != cue["shot"] or take["ground"] != cue["ground"]:
                return False
            if take["cluster"] != plan["cluster"] or \
                    take["camera_axis"] != plan["camera_axis"]:
                return False
            finish = cue["start_minute"] + take["estimated_minutes"]
            if cue["finish_minute"] != finish:
                return False
            if cue["start_minute"] < take["earliest"] or finish > take["clear_by"]:
                return False
            if cue["shot"] in blocked_shots:
                return False
            cues.append({
                "unit": entry["unit"], "shot": cue["shot"], "ground": cue["ground"],
                "start_minute": cue["start_minute"], "finish_minute": finish,
            })
    if len({cue["shot"] for cue in cues}) != len(cues):
        return False
    for index, left in enumerate(cues):
        for right in cues[index + 1:]:
            if (left["ground"] == right["ground"] or left["unit"] == right["unit"]) \
                    and _overlaps(left, right):
                return False
        for blocked in blockers:
            if (left["ground"] == blocked["ground"] or left["unit"] == blocked["unit"]) \
                    and (left["start_minute"] < blocked["finish"]
                         and blocked["start"] < left["finish_minute"]):
                return False
    return True


def _sign_entry(conn, row, entry, signer):
    sheet = Sheet(
        survey_id=row["survey_id"], cluster=row["cluster"], unit=entry["unit"],
        cues=[Cue(take_id=cue["take_id"], start_minute=cue["start_minute"])
              for cue in entry["cues"]],
    )
    rows = cue_rows(conn, sheet)
    check_overlaps(conn, row["shoot_day"], entry["unit"], rows)
    signed = insert_sheet(conn, row["survey_id"], row["shoot_day"], row["cluster"],
                          row["camera_axis"], entry["unit"], signer, rows)
    return signed["sheet"]["id"]


def _signed(conn, row):
    return {
        "plan": render(row),
        "sheet_ids": [row["sheet_a_id"], row["sheet_b_id"]],
        "sheets": [get_sheet(conn, row["sheet_a_id"]), get_sheet(conn, row["sheet_b_id"])],
    }


def _supersede(conn, row, survey, units):
    """Retire a stale plan and plan again under current conditions."""
    conn.execute(
        "UPDATE joint_plans SET status='superseded' WHERE id=%s", (row["id"],)
    )
    fresh = _plan_now(conn, survey, units, row["requested_cluster"])
    if fresh is None:
        return {
            "detail": "Conditions changed and no two-unit plan fits the current windows",
            "superseded_plan_id": row["id"],
            "plan": None,
        }
    new_id = _store(conn, survey, units, fresh, row["requested_cluster"])
    conn.execute(
        "UPDATE joint_plans SET superseded_by=%s WHERE id=%s", (new_id, row["id"])
    )
    return {
        "detail": "Conditions changed; the plan was recomputed and needs confirmation again",
        "superseded_plan_id": row["id"],
        "plan": render(_row(conn, new_id)),
    }


def confirm(conn, plan_id, signer):
    """Sign both sheets of a plan; returns ``(http_status, payload)``.

    Confirming is all-or-nothing.  When the stored plan no longer fits - a
    shot was taken by another call sheet or a ground window was shortened -
    neither unit is signed: the plan is retired and a fresh plan for the same
    two units is returned unsigned for another confirmation.  Retrying a
    confirmed plan never opens a second pair of sheets; the original two call
    sheets are returned.
    """
    location_schedule(conn)
    row = _row(conn, plan_id, lock=True)

    if row["status"] == "signed":
        return 200, _signed(conn, row)

    if row["status"] == "superseded":
        # Follow the replacement chain so a retry against an old id resolves
        # to whatever was actually signed, if anything.
        seen = {row["id"]}
        while row["status"] == "superseded" and row["superseded_by"] is not None:
            if row["superseded_by"] in seen:
                raise DomainError(409, "Joint plan chain is inconsistent")
            seen.add(row["superseded_by"])
            row = _row(conn, row["superseded_by"], lock=True)
        if row["status"] == "signed":
            return 200, _signed(conn, row)
        return 409, {
            "detail": "This plan was superseded; confirm the replacement plan",
            "superseded_plan_id": plan_id,
            "plan": render(row),
        }

    survey = get(conn, row["survey_id"])
    day = survey["shoot_day"]
    meter_day(conn, day)
    if cutoff(conn, day) != survey["cutoff"]:
        raise DomainError(409, "New meter takes require resurveying this shoot day")

    units = [row["unit_a"], row["unit_b"]]
    takes = _takes(conn, row["survey_id"])
    if not _plan_still_fits(row["plan"], takes, _blockers(conn, day)):
        return 409, _supersede(conn, row, survey, units)

    first = _sign_entry(conn, row, row["plan"]["units"][0], signer)
    second = _sign_entry(conn, row, row["plan"]["units"][1], signer)
    conn.execute(
        """UPDATE joint_plans
           SET status='signed', sheet_a_id=%s, sheet_b_id=%s, signed_at=now()
           WHERE id=%s""",
        (first, second, row["id"]),
    )
    return 200, _signed(conn, _row(conn, row["id"]))
