"""Integration tests for joint plan signing and revalidation.

These run against a real PostgreSQL database selected by ``DATABASE_URL``;
they are skipped when the schema cannot be reached so the pure planner tests
stay usable without a database.
"""

import os

import pytest

pytest.importorskip("psycopg")

if not os.environ.get("DATABASE_URL"):
    pytest.skip("DATABASE_URL is not configured", allow_module_level=True)

from core.db import transaction  # noqa: E402
from core.errors import DomainError  # noqa: E402
from domain import joint_plans  # noqa: E402
from domain.surveys import calculate  # noqa: E402

DAY = "2026-11-25"
GROUNDS = [("corner", "街角", 0, 600), ("brick", "红砖", 0, 600), ("lane", "巷道", 0, 600)]
SHOTS = [("j1", 20), ("j2", 20), ("j3", 20), ("j4", 20), ("j5", 20), ("j6", 20)]
TAKES = [
    ("j1", "corner", "a", 20.0, 0.23, 0.12, 0.26),
    ("j2", "corner", "b", 21.0, 0.24, 0.12, 0.25),
    ("j3", "brick", "c", 20.5, 0.235, 0.12, 0.255),
    ("j4", "brick", "d", 21.5, 0.245, 0.12, 0.245),
    ("j5", "lane", "e", 20.2, 0.232, 0.12, 0.252),
    ("j6", "lane", "f", 21.2, 0.242, 0.12, 0.248),
]


def _database_ready():
    if not os.environ.get("DATABASE_URL"):
        return False
    try:
        with transaction() as conn:
            conn.execute("SELECT 1 FROM joint_plans LIMIT 1")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _database_ready(), reason="joint-plan schema is not reachable"
)

@pytest.fixture()
def survey_id():
    with transaction() as conn:
        conn.execute("DELETE FROM joint_plans")
        conn.execute("DELETE FROM surface_calls")
        conn.execute("DELETE FROM call_sheets")
        conn.execute("DELETE FROM survey_members")
        conn.execute("DELETE FROM reflection_surveys")
        conn.execute("DELETE FROM reflection_takes")
        conn.execute("DELETE FROM exterior_shots")
        conn.execute("DELETE FROM wet_grounds")
        for code, landmark, earliest, clear_by in GROUNDS:
            conn.execute(
                "INSERT INTO wet_grounds VALUES (%s,%s,%s,%s)",
                (code, landmark, earliest, clear_by),
            )
        for code, duration in SHOTS:
            conn.execute(
                "INSERT INTO exterior_shots VALUES (%s,%s,%s,%s,%s)",
                (code, DAY, "upstreet", code, duration),
            )
        for take in TAKES:
            conn.execute(
                """INSERT INTO reflection_takes
                       (shot,ground,meter_tag,pitch,highlight,ripple,warm_ratio)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                take,
            )
        return calculate(conn, DAY, 10)["survey_id"]


@pytest.fixture()
def signer():
    with transaction() as conn:
        row = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
        if row is None:
            row = conn.execute(
                """INSERT INTO users(username,password,role)
                   VALUES ('tester','x:x','admin') RETURNING id"""
            ).fetchone()
        return row["id"]


def test_confirm_signs_two_sheets_once(survey_id, signer):
    with transaction() as conn:
        plan_id = joint_plans.create(conn, survey_id, ["甲组", "乙组"], None)["id"]
    with transaction() as conn:
        status, payload = joint_plans.confirm(conn, plan_id, signer)
    assert status == 200
    assert len(payload["sheet_ids"]) == 2
    units = {sheet["sheet"]["unit"] for sheet in payload["sheets"]}
    assert units == {"甲组", "乙组"}
    with transaction() as conn:
        status2, payload2 = joint_plans.confirm(conn, plan_id, signer)
        count = conn.execute("SELECT count(*) AS n FROM call_sheets").fetchone()["n"]
    assert status2 == 200
    assert payload2["sheet_ids"] == payload["sheet_ids"]
    assert count == 2


def test_competing_booking_invalidates_and_opens_nothing(survey_id, signer):
    with transaction() as conn:
        plan = joint_plans.create(conn, survey_id, ["甲组", "乙组"], None)
        plan_id = plan["id"]
        blocked = plan["units"][0]["cues"][0]
        sheet = conn.execute(
            """INSERT INTO call_sheets
                   (survey_id,shoot_day,cluster,camera_axis,unit,signed_by)
               VALUES (%s,%s,%s,%s,'抢先组',%s) RETURNING id""",
            (survey_id, DAY, plan["cluster"], plan["camera_axis"], signer),
        ).fetchone()
        conn.execute(
            "INSERT INTO surface_calls VALUES (%s,%s,%s,%s,%s,%s)",
            (sheet["id"], blocked["shot"], blocked["ground"],
             blocked["take_id"], blocked["start_minute"], blocked["finish_minute"]),
        )
    with transaction() as conn:
        status, payload = joint_plans.confirm(conn, plan_id, signer)
        units = {row["unit"] for row in conn.execute(
            "SELECT unit FROM call_sheets").fetchall()}
        replacement = payload["plan"]
    assert status == 409
    assert "甲组" not in units and "乙组" not in units
    assert replacement is not None and replacement["status"] == "planned"


def test_shortened_window_invalidates_plan(survey_id, signer):
    with transaction() as conn:
        plan = joint_plans.create(conn, survey_id, ["甲组", "乙组"], None)
        plan_id = plan["id"]
        blocked = plan["units"][0]["cues"][0]
        conn.execute(
            "UPDATE wet_grounds SET clear_by=1 WHERE code=%s", (blocked["ground"],)
        )
    with transaction() as conn:
        status, payload = joint_plans.confirm(conn, plan_id, signer)
        sheets = conn.execute("SELECT count(*) AS n FROM call_sheets").fetchone()["n"]
    assert status == 409
    assert sheets == 0
    assert payload["plan"] is not None


def test_confirmation_returns_original_pair_on_retry(survey_id, signer):
    with transaction() as conn:
        plan_id = joint_plans.create(conn, survey_id, ["甲组", "乙组"], None)["id"]
        first = joint_plans.confirm(conn, plan_id, signer)
    with transaction() as conn:
        retry = joint_plans.confirm(conn, plan_id, signer)
        count = conn.execute("SELECT count(*) AS n FROM call_sheets").fetchone()["n"]
    assert first[0] == retry[0] == 200
    assert first[1]["sheet_ids"] == retry[1]["sheet_ids"]
    assert count == 2


def test_late_takes_invalidate_survey(survey_id, signer):
    with transaction() as conn:
        plan_id = joint_plans.create(conn, survey_id, ["甲组", "乙组"], None)["id"]
        conn.execute(
            """INSERT INTO reflection_takes
                   (shot,ground,meter_tag,pitch,highlight,ripple,warm_ratio)
               VALUES ('j1','corner','late',20,0.2,0.1,0.2)"""
        )
        with pytest.raises(DomainError) as error:
            joint_plans.confirm(conn, plan_id, signer)
    assert error.value.status == 409
