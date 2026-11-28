from core.errors import DomainError
from domain.day_locks import location_schedule


def ground(conn, code):
    item = conn.execute("SELECT * FROM wet_grounds WHERE code=%s", (code,)).fetchone()
    if item is None:
        raise DomainError(404, "Ground patch not found")
    return item


def add(conn, body):
    return conn.execute(
        """INSERT INTO wet_grounds (code,landmark,earliest,clear_by)
           VALUES (%(code)s,%(landmark)s,%(earliest)s,%(clear_by)s) RETURNING *""",
        body.model_dump()
    ).fetchone()


def move(conn, code, body):
    location_schedule(conn)
    ground(conn, code)
    occupied = conn.execute(
        """SELECT 1 FROM surface_calls c JOIN call_sheets s ON s.id=c.sheet_id
           WHERE s.cancelled_at IS NULL AND c.ground=%s AND
               (c.start_minute<%s OR c.finish_minute>%s) LIMIT 1""",
        (code, body.earliest, body.clear_by),
    ).fetchone()
    if occupied:
        raise DomainError(409, "Revoke the affected call sheet before shortening the access window")
    return conn.execute(
        "UPDATE wet_grounds SET earliest=%s, clear_by=%s WHERE code=%s RETURNING *",
        (body.earliest, body.clear_by, code),
    ).fetchone()
