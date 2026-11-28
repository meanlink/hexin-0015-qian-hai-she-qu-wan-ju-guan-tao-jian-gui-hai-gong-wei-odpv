from core.errors import DomainError

from .circulation import load_loan
from .manifest import remaining_parts
from .receipts import receipt_view


def recover(conn, ref, component, quantity, operator_name):
    loan = load_loan(conn, ref, lock=True)
    if loan["state"] != "shortage":
        raise DomainError(409, "kit is not awaiting shortage clearance")
    outstanding = {row["component"]: row["missing"] for row in remaining_parts(conn, ref)}
    if quantity > outstanding.get(component, 0):
        raise DomainError(409, "recovered quantity exceeds the documented shortage")
    conn.execute(
        """
        INSERT INTO shortage_recovery (loan_ref,component,quantity,reconciled_by)
        VALUES (%s,%s,%s,%s)
        """,
        (ref, component, quantity, operator_name),
    )
    if quantity == sum(outstanding.values()):
        conn.execute("UPDATE kit_loan SET state='returned' WHERE ref=%s", (ref,))
    return receipt_view(conn, ref)
