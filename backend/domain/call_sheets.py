from core.errors import DomainError
from domain.continuity_rules import cue_rows
from domain.day_locks import location_schedule, meter_day
from domain.ground_conflicts import check_overlaps
from domain.reflections import cutoff
from domain.surveys import get


def get_sheet(conn, sheet_id):
    sheet = conn.execute("SELECT * FROM call_sheets WHERE id=%s", (sheet_id,)).fetchone()
    if sheet is None:
        raise DomainError(404, "Call sheet not found")
    calls = conn.execute(
        "SELECT * FROM surface_calls WHERE sheet_id=%s ORDER BY start_minute", (sheet_id,)
    ).fetchall()
    return {"sheet": sheet, "calls": calls}


def insert_sheet(conn, survey_id, day, cluster, camera_axis, unit, signer, rows):
    sheet = conn.execute(
        """INSERT INTO call_sheets(survey_id,shoot_day,cluster,camera_axis,unit,signed_by)
           VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
        (survey_id, day, cluster, camera_axis, unit, signer),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO surface_calls VALUES (%s,%s,%s,%s,%s,%s)",
            [(sheet["id"], row["shot"], row["ground"], row["id"], row["start"], row["finish"])
             for row in rows],
        )
    return get_sheet(conn, sheet["id"])


def sign(conn, body, signer):
    location_schedule(conn)
    survey = get(conn, body.survey_id)
    day = survey["shoot_day"]
    meter_day(conn, day)
    if cutoff(conn, day) != survey["cutoff"]:
        raise DomainError(409, "New meter takes require resurveying this shoot day")
    rows = cue_rows(conn, body)
    check_overlaps(conn, day, body.unit, rows)
    return insert_sheet(conn, body.survey_id, day, body.cluster, rows[0]["camera_axis"],
                        body.unit, signer, rows)


def cancel(conn, sheet_id):
    location_schedule(conn)
    row = conn.execute(
        "UPDATE call_sheets SET cancelled_at=now() WHERE id=%s AND cancelled_at IS NULL RETURNING id",
        (sheet_id,),
    ).fetchone()
    if row is None:
        raise DomainError(409, "Only a signed active call sheet can be cancelled")
    return get_sheet(conn, sheet_id)
