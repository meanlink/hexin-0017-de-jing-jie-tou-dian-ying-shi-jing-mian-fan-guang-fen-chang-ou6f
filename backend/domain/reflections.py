from domain.day_locks import meter_day
from domain.grounds import ground
from domain.shots import shot


def record(conn, body):
    camera = shot(conn, body.shot)
    ground(conn, body.ground)
    meter_day(conn, camera["shoot_day"])
    return conn.execute(
        """INSERT INTO reflection_takes (shot,ground,meter_tag,pitch,highlight,ripple,warm_ratio)
           VALUES (%(shot)s,%(ground)s,%(meter_tag)s,%(pitch)s,%(highlight)s,%(ripple)s,%(warm_ratio)s)
           RETURNING *""", body.model_dump(),
    ).fetchone()


def day_takes(conn, day, *, limit):
    return conn.execute(
        """SELECT t.*, s.camera_axis FROM reflection_takes t
           JOIN exterior_shots s ON t.shot=s.code WHERE s.shoot_day=%s
           ORDER BY t.id DESC LIMIT %s""", (day, limit),
    ).fetchall()


def cutoff(conn, day):
    entry = conn.execute(
        """SELECT max(t.id) AS cutoff FROM reflection_takes t
           JOIN exterior_shots s ON t.shot=s.code WHERE s.shoot_day=%s""", (day,),
    ).fetchone()
    return entry["cutoff"]
