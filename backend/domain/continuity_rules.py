from core.errors import DomainError


def cue_rows(conn, sheet):
    takes = {cue.take_id: cue.start_minute for cue in sheet.cues}
    if len(takes) != len(sheet.cues):
        raise DomainError(409, "The same take cannot appear twice in a call sheet")
    rows = conn.execute(
        """SELECT t.id, t.shot, t.ground, s.camera_axis, s.estimated_minutes, g.earliest, g.clear_by
           FROM survey_members m JOIN reflection_takes t ON t.id=m.take_id
           JOIN exterior_shots s ON s.code=t.shot JOIN wet_grounds g ON g.code=t.ground
           WHERE m.survey_id=%s AND m.cluster=%s AND t.id=ANY(%s)""",
        (sheet.survey_id, sheet.cluster, list(takes)),
    ).fetchall()
    if len(rows) != len(takes):
        raise DomainError(409, "Every take on one sheet must belong to the chosen reflection group")
    if len({row["shot"] for row in rows}) != len(rows):
        raise DomainError(409, "Select one ground and take per shot")
    if len({row["camera_axis"] for row in rows}) != 1:
        raise DomainError(409, "Continuity group crosses the camera axis")
    for row in rows:
        row["start"] = takes[row["id"]]
        row["finish"] = row["start"] + row["estimated_minutes"]
        if row["start"] < row["earliest"] or row["finish"] > row["clear_by"]:
            raise DomainError(409, f"Scheduled shot exceeds access window at {row['ground']}")
    return sorted(rows, key=lambda row: row["start"])
