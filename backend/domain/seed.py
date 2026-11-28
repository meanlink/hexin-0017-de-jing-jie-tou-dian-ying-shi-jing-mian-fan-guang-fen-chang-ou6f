from domain.seed_fixtures import DATE, GROUNDS, SHOTS, TAKES


def seed(conn):
    for code, axis, description, duration in SHOTS:
        conn.execute(
            "INSERT INTO exterior_shots VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (code, DATE, axis, description, duration),
        )
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO wet_grounds VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", GROUNDS)
        cursor.executemany(
            """INSERT INTO reflection_takes (shot,ground,meter_tag,pitch,highlight,ripple,warm_ratio)
               VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""", TAKES,
        )
