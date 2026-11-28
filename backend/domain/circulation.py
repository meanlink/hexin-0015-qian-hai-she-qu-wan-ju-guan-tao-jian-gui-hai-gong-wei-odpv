from core.errors import DomainError


def load_loan(conn, ref, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = conn.execute("SELECT * FROM kit_loan WHERE ref=%s" + suffix, (ref,)).fetchone()
    if row is None:
        raise DomainError(404, "unknown loan reference")
    return row


def checkout(conn, spec):
    kit = conn.execute("SELECT code FROM play_kit WHERE code=%s FOR UPDATE", (spec.kit_code,)).fetchone()
    if kit is None:
        raise DomainError(404, "unknown play kit")
    if conn.execute(
        "SELECT 1 FROM kit_loan WHERE kit_code=%s AND state <> 'returned'", (spec.kit_code,)
    ).fetchone():
        raise DomainError(409, "kit is loaned or awaiting shortage clearance")
    loan = conn.execute(
        """
        INSERT INTO kit_loan (ref, kit_code, member_code, due_on, state)
        VALUES (%s,%s,%s,%s,'out') ON CONFLICT DO NOTHING RETURNING *
        """,
        (spec.ref, spec.kit_code, spec.member_code, spec.due_on),
    ).fetchone()
    if loan is None:
        raise DomainError(409, "loan reference has already been used")
    return loan


def shelf(conn):
    return conn.execute(
        """
        SELECT k.code, k.title, k.purpose, (l.ref IS NULL) AS available,
               l.state AS circulation_state
        FROM play_kit AS k LEFT JOIN kit_loan AS l ON l.kit_code=k.code AND l.state <> 'returned'
        ORDER BY k.code
        """
    ).fetchall()
