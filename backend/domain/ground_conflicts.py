from core.errors import DomainError


def check_overlaps(conn, day, unit, rows):
    for previous, next_row in zip(rows, rows[1:]):
        if previous["finish"] > next_row["start"]:
            raise DomainError(409, "The shooting unit cannot cover overlapping calls")
    for row in rows:
        clash = conn.execute(
            """SELECT c.shot, c.ground FROM surface_calls c JOIN call_sheets s ON s.id=c.sheet_id
               WHERE s.shoot_day=%s AND s.cancelled_at IS NULL
               AND (c.shot=%s OR ((c.ground=%s OR s.unit=%s) AND c.start_minute<%s AND c.finish_minute>%s))
               LIMIT 1""",
            (day, row["shot"], row["ground"], unit, row["finish"], row["start"]),
        ).fetchone()
        if clash:
            raise DomainError(409, f"Existing call already holds {clash['shot']} at {clash['ground']}")
