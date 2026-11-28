from core.errors import DomainError


def shot(conn, code):
    item = conn.execute("SELECT * FROM exterior_shots WHERE code=%s", (code,)).fetchone()
    if item is None:
        raise DomainError(404, "Camera shot not found")
    return item


def add(conn, body):
    return conn.execute(
        """INSERT INTO exterior_shots (code,shoot_day,camera_axis,description,estimated_minutes)
           VALUES (%(code)s,%(shoot_day)s,%(camera_axis)s,%(description)s,%(estimated_minutes)s)
           RETURNING *""", body.model_dump()
    ).fetchone()
