from datetime import timedelta

from core.errors import DomainError


def operating_history(conn, first_day):
    rows = conn.execute(
        """
        SELECT day, open_day, received, source FROM workshop_tally WHERE day < %s ORDER BY day
        """,
        (first_day,),
    ).fetchall()
    observed = [(row["day"], row["received"]) for row in rows if row["open_day"] and row["source"] != "practice"]
    if len(observed) < 28:
        raise DomainError(409, "forecast requires at least 28 open operational days")
    return observed, {
        "holiday_records_excluded": sum(not row["open_day"] for row in rows),
        "practice_records_excluded": sum(row["source"] == "practice" for row in rows),
    }


def horizons(conn, first_day, horizon):
    stop = first_day + timedelta(days=horizon)
    if conn.execute(
        "SELECT 1 FROM workshop_tally WHERE day >= %s AND day < %s AND source <> 'practice' LIMIT 1",
        (first_day, stop),
    ).fetchone():
        raise DomainError(409, "projection horizon includes a completed or archived date")
    windows = conn.execute(
        """
        SELECT * FROM bench_window WHERE day >= %s AND day < %s ORDER BY day
        """,
        (first_day, stop),
    ).fetchall()
    if len(windows) != horizon or any(window["state"] == "closed" for window in windows):
        raise DomainError(409, "publish the whole target workbench calendar before projecting")
    return windows
