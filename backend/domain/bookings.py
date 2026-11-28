from core.errors import DomainError

from .bench import active_count, bookable_window
from .bench import capacity as bench_capacity
from .circulation import load_loan


def current_booking(conn, ref):
    return conn.execute(
        """
        SELECT * FROM bench_booking WHERE loan_ref=%s AND state IN ('reserved','arrived')
        """,
        (ref,),
    ).fetchone()


def unreserve(conn, booking_id):
    conn.execute("UPDATE bench_booking SET state='released' WHERE id=%s", (booking_id,))


def schedule(conn, ref, day):
    loan = load_loan(conn, ref, lock=True)
    if loan["state"] != "out":
        raise DomainError(409, "only an outstanding kit can reserve an intake slot")
    prior = current_booking(conn, ref)
    if prior and prior["day"] == day:
        return prior
    window = bookable_window(conn, day)
    if active_count(conn, day) >= bench_capacity(window):
        raise DomainError(409, "the staffed window has no remaining inspection slots")
    if prior:
        unreserve(conn, prior["id"])
    return conn.execute(
        """
        INSERT INTO bench_booking (loan_ref, day, state)
        VALUES (%s,%s,'reserved') RETURNING *
        """,
        (ref, day),
    ).fetchone()


def admit(conn, ref):
    loan = load_loan(conn, ref, lock=True)
    booking = current_booking(conn, ref)
    if loan["state"] != "out" or booking is None:
        raise DomainError(409, "an outstanding reservation is required to receive a kit")
    bookable_window(conn, booking["day"])
    conn.execute("UPDATE kit_loan SET state='arrived' WHERE ref=%s", (ref,))
    return conn.execute(
        "UPDATE bench_booking SET state='arrived' WHERE id=%s RETURNING *", (booking["id"],)
    ).fetchone()
