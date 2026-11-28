from datetime import date, timedelta
from random import Random

FIRST_FORECAST_DAY = date(2026, 11, 25)


def seed_calendar(conn):
    start = date(2026, 9, 1)
    randomizer = Random(60785)
    for offset in range((FIRST_FORECAST_DAY - start).days):
        day = start + timedelta(days=offset)
        open_day = day.weekday() not in (0, 1)
        rehearsal = open_day and offset % 17 == 0
        count = (96 if rehearsal else 3 + day.weekday() + randomizer.randint(0, 3)) if open_day else 0
        conn.execute(
            """
            INSERT INTO workshop_tally(day,open_day,received,source)
            VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING
            """,
            (day, open_day, count, "practice" if rehearsal else "archive"),
        )

    for offset in range(14):
        day = FIRST_FORECAST_DAY + timedelta(days=offset)
        holiday = day.weekday() in (0, 1)
        conn.execute(
            """
            INSERT INTO bench_window(day,staffing_minutes,minutes_per_check,state)
            VALUES (%s,%s,15,%s) ON CONFLICT DO NOTHING
            """,
            (day, 0 if holiday else 30, "holiday" if holiday else "open"),
        )
