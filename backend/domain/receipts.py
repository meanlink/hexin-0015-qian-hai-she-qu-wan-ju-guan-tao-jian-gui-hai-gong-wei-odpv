from core.errors import DomainError

from .bench import bookable_window
from .bookings import current_booking
from .circulation import load_loan
from .manifest import inventory, remaining_parts, verify_count


def receipt_view(conn, ref):
    loan = load_loan(conn, ref)
    receipt = conn.execute(
        """
        SELECT r.*, b.day AS intake_day FROM return_receipt AS r
        JOIN bench_booking AS b ON b.id=r.booking_id WHERE r.loan_ref=%s
        """,
        (ref,),
    ).fetchone()
    if receipt is None:
        raise DomainError(404, "kit has not completed intake inspection")
    return {"loan": loan, "receipt": receipt, "components": remaining_parts(conn, ref)}


def inspect_kit(conn, ref, counts, operator_name):
    loan = load_loan(conn, ref, lock=True)
    booking = current_booking(conn, ref)
    if loan["state"] != "arrived" or booking is None:
        raise DomainError(409, "kit must be received at the workbench before counting")
    bookable_window(conn, booking["day"])
    expected = inventory(conn, loan["kit_code"])
    verify_count(expected, counts)
    conn.execute(
        "INSERT INTO return_receipt (loan_ref,booking_id,checked_by) VALUES (%s,%s,%s)",
        (ref, booking["id"], operator_name),
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO component_count (loan_ref,component,expected,received) VALUES (%s,%s,%s,%s)",
            [(ref, name, qty, counts[name]) for name, qty in expected.items()],
        )
    state = "returned" if counts == expected else "shortage"
    conn.execute("UPDATE bench_booking SET state='served' WHERE id=%s", (booking["id"],))
    conn.execute("UPDATE kit_loan SET state=%s WHERE ref=%s", (state, ref))
    return receipt_view(conn, ref)
