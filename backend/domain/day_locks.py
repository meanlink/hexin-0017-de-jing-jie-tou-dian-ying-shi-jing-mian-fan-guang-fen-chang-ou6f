def location_schedule(conn):
    conn.execute("SELECT pg_advisory_xact_lock(17707120)")


def meter_day(conn, shoot_day):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 17707121))", (str(shoot_day),))
