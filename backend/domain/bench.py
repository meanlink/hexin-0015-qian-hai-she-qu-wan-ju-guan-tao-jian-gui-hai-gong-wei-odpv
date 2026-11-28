from core.errors import DomainError


def load_window(conn, day, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    window = conn.execute("SELECT * FROM bench_window WHERE day=%s" + suffix, (day,)).fetchone()
    if window is None:
        raise DomainError(404, "unknown workbench window")
    return window


def capacity(window):
    return window["staffing_minutes"] // window["minutes_per_check"]


def bookable_window(conn, day):
    window = load_window(conn, day, lock=True)
    if window["state"] != "open":
        raise DomainError(409, "return desk is not open for that date")
    return window


def active_count(conn, day):
    return conn.execute(
        "SELECT count(*) AS used FROM bench_booking WHERE day=%s AND state <> 'released'",
        (day,),
    ).fetchone()["used"]


def publish_window(conn, day, draft):
    if draft.holiday and draft.staffing_minutes != 0:
        raise DomainError(409, "a holiday cannot have staffed inspection time")
    if not draft.holiday and draft.staffing_minutes < draft.minutes_per_check:
        raise DomainError(409, "an open window requires at least one inspection slot")
    state = "holiday" if draft.holiday else "open"
    stored = conn.execute(
        """
        INSERT INTO bench_window(day,staffing_minutes,minutes_per_check,state)
        VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *
        """,
        (day, draft.staffing_minutes, draft.minutes_per_check, state),
    ).fetchone()
    if not stored:
        raise DomainError(409, "calendar day already published")
    return {**stored, "capacity": capacity(stored)}
