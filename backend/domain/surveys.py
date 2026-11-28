from psycopg.types.json import Jsonb

from core.errors import DomainError
from domain.agglomeration import summarize, survey_groups
from domain.day_locks import meter_day
from domain.reflections import day_takes

MAX_TAKES = 400


def calculate(conn, day, threshold):
    meter_day(conn, day)
    takes = day_takes(conn, day, limit=MAX_TAKES + 1)
    if len(takes) > MAX_TAKES:
        raise DomainError(409, "More than 400 takes, split the survey across shooting days")
    clusters = summarize(survey_groups(takes[::-1], threshold))
    report = {"method": "Ward agglomerative", "take_count": len(takes), "clusters": clusters}
    record = conn.execute(
        """INSERT INTO reflection_surveys(shoot_day,cutoff,distance,report)
           VALUES (%s,%s,%s,%s) RETURNING id""",
        (day, takes[0]["id"], threshold, Jsonb(report)),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO survey_members VALUES (%s,%s,%s)",
            [(record["id"], take, group["cluster"]) for group in clusters for take in group["takes"]],
        )
    return {"survey_id": record["id"], **report}


def get(conn, survey_id):
    survey = conn.execute("SELECT * FROM reflection_surveys WHERE id=%s", (survey_id,)).fetchone()
    if survey is None:
        raise DomainError(404, "Continuity survey does not exist")
    return survey
