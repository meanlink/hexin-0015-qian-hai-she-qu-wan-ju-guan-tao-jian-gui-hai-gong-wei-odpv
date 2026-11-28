from core.errors import DomainError


def inventory(conn, kit_code):
    rows = conn.execute(
        "SELECT component, required FROM kit_manifest WHERE kit_code=%s ORDER BY component", (kit_code,)
    ).fetchall()
    return {row["component"]: row["required"] for row in rows}


def verify_count(expected, found):
    if not expected or expected.keys() != found.keys():
        raise DomainError(409, "every manifest component must be counted exactly once, including zero")
    if any(found[name] > quantity for name, quantity in expected.items()):
        raise DomainError(409, "separate foreign or excess parts before closing the count")


def remaining_parts(conn, ref):
    return conn.execute(
        """
        SELECT c.component, c.expected, c.received,
               coalesce(sum(r.quantity),0) AS recovered,
               c.expected - c.received - coalesce(sum(r.quantity),0) AS missing
        FROM component_count AS c LEFT JOIN shortage_recovery AS r
          ON r.loan_ref=c.loan_ref AND r.component=c.component
        WHERE c.loan_ref=%s GROUP BY c.loan_ref, c.component ORDER BY c.component
        """,
        (ref,),
    ).fetchall()
