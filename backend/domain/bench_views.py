from core.errors import DomainError

from .bench import active_count, bookable_window, capacity, load_window


def inspect_window(conn, day):
    window = load_window(conn, day)
    tickets = conn.execute(
        """
        SELECT b.id, b.loan_ref, b.state, l.kit_code, l.state AS kit_return_state
        FROM bench_booking AS b JOIN kit_loan AS l ON l.ref=b.loan_ref
        WHERE b.day=%s ORDER BY b.id
        """,
        (day,),
    ).fetchall()
    bound = capacity(window)
    latest_plan = conn.execute(
        """
        SELECT basis_projection,previous_minutes,new_minutes,planned_by
        FROM bench_staffing_revision WHERE day=%s ORDER BY id DESC LIMIT 1
        """,
        (day,),
    ).fetchone()
    return {
        **window,
        "capacity": bound,
        "used": active_count(conn, day),
        "tickets": tickets,
        "latest_staffing_plan": latest_plan,
    }


def close_window(conn, day):
    bookable_window(conn, day)
    if conn.execute(
        "SELECT 1 FROM bench_booking WHERE day=%s AND state='arrived' LIMIT 1", (day,)
    ).fetchone():
        raise DomainError(409, "physically received kits still await inspection")
    conn.execute("UPDATE bench_booking SET state='released' WHERE day=%s AND state='reserved'", (day,))
    conn.execute("UPDATE bench_window SET state='closed' WHERE day=%s", (day,))
    conn.execute(
        """
        INSERT INTO workshop_tally (day,open_day,received,source)
        SELECT %s,true,count(*),'workshop' FROM bench_booking WHERE day=%s AND state='served'
        """,
        (day, day),
    )
    return inspect_window(conn, day)
