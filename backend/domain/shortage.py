import hashlib
import random
from datetime import date, timedelta

from psycopg.types.json import Jsonb

from core.config import PROJECT_ID, SHORTAGE_MIN_TRAINING
from core.errors import DomainError

from .shortage_model import FEATURE_KEYS, build_scorer

CAMPAIGN_LOCK = 884302
WINDOW_DAYS = 7
CHASE = "chase"
WAIT = "wait"
CLEARED = "cleared"

# Clearance is derived from the intake counts plus the reconciliation ledger.
# A ticket is cleared on the first day its documented shortage is fully received.
_CLEARANCE_CTE = """
documented AS (
    SELECT loan_ref, sum(expected - received) AS missing
    FROM component_count GROUP BY loan_ref
), ledger AS (
    SELECT r.loan_ref, r.reconciled_at::date AS recovered_on,
           sum(r.quantity) OVER (
               PARTITION BY r.loan_ref ORDER BY r.reconciled_at, r.id
           ) AS running,
           d.missing
    FROM shortage_recovery AS r
    JOIN documented AS d USING (loan_ref)
    WHERE r.reconciled_at::date <= %(cutoff)s
), clearance AS (
    SELECT loan_ref, min(recovered_on) AS cleared_on
    FROM ledger WHERE running >= missing GROUP BY loan_ref
)
"""


def _draw_seed(day):
    """Deterministic per-day lottery seed so a retried submission draws the same way."""
    digest = hashlib.sha256(f"{PROJECT_ID}:shortage:{day.isoformat()}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % (2**63)


def load_list(conn, day):
    return conn.execute("SELECT * FROM shortage_daily_list WHERE day=%s", (day,)).fetchone()


def training_rows(conn, day):
    """Settled waiting-group tickets only, labelled by records known on `day`.

    Both the seven-day window and the reconciliation cutoff end on or before the
    list day, so a label can never leak a part arrival that happened afterwards.
    """
    return conn.execute(
        f"""
        WITH {_CLEARANCE_CTE}
        SELECT a.features,
               CASE WHEN c.cleared_on BETWEEN a.assigned_on AND a.settle_on - 1
                    THEN 'cleared' ELSE 'still_short' END AS outcome
        FROM shortage_assignment AS a
        LEFT JOIN clearance AS c USING (loan_ref)
        WHERE a.trial_group = %(group)s AND a.settle_on <= %(cutoff)s
        ORDER BY a.settle_on, a.id
        """,
        {"cutoff": day, "group": WAIT},
    ).fetchall()


def _candidates(conn, day):
    """Shortage tickets that still had missing parts at the start of `day`.

    Candidates come from the inspection records, not from the kit's current
    state, so re-running an old day cannot silently drop tickets that were
    cleared afterwards.
    """
    return conn.execute(
        """
        WITH documented AS (
            SELECT loan_ref, sum(expected - received) AS missing
            FROM component_count GROUP BY loan_ref
        ), recovered AS (
            SELECT loan_ref, sum(quantity) AS quantity
            FROM shortage_recovery
            WHERE reconciled_at::date <= %(cutoff)s
            GROUP BY loan_ref
        )
        SELECT d.loan_ref AS ref
        FROM documented AS d
        JOIN return_receipt AS r ON r.loan_ref = d.loan_ref
        LEFT JOIN recovered AS f ON f.loan_ref = d.loan_ref
        LEFT JOIN shortage_assignment AS a ON a.loan_ref = d.loan_ref
        WHERE d.missing > 0
          AND r.inspected_at::date <= %(cutoff)s
          AND d.missing - coalesce(f.quantity, 0) > 0
          AND a.id IS NULL
        ORDER BY d.loan_ref
        """,
        {"cutoff": day},
    ).fetchall()


def _inspected_on(conn, ref):
    row = conn.execute(
        "SELECT inspected_at FROM return_receipt WHERE loan_ref=%s", (ref,)
    ).fetchone()
    if row is None:
        raise DomainError(409, "a shortage ticket requires a completed inspection")
    return row["inspected_at"].date()


def _feature_snapshot(conn, ref, assigned_on):
    """Count and recovery records already dated on or before the list day.

    This is captured before any assignment row exists, so scoring sees only
    pre-grouping history; a back-dated list cannot see later part arrivals.
    """
    parts = conn.execute(
        """
        SELECT c.component, c.expected, c.received,
               coalesce(sum(r.quantity), 0) AS recovered,
               count(r.id) AS recovery_events
        FROM component_count AS c
        LEFT JOIN shortage_recovery AS r
          ON r.loan_ref = c.loan_ref AND r.component = c.component
         AND r.reconciled_at::date <= %s
        WHERE c.loan_ref = %s
        GROUP BY c.component, c.expected, c.received
        """,
        (assigned_on, ref),
    ).fetchall()
    expected_total = sum(part["expected"] for part in parts)
    missing_units = sum(part["expected"] - part["received"] - part["recovered"] for part in parts)
    missing_components = sum(
        part["expected"] - part["received"] - part["recovered"] > 0 for part in parts
    )
    return {
        "missing_units": missing_units,
        "missing_components": missing_components,
        "missing_ratio": round(missing_units / expected_total, 6) if expected_total else 0.0,
        "age_days": max(0, (assigned_on - _inspected_on(conn, ref)).days),
        "partial_recoveries": sum(part["recovery_events"] for part in parts),
    }


def _select(scored, quota, policy, rng):
    shuffled = list(scored)
    rng.shuffle(shuffled)
    if policy == "risk":
        return sorted(shuffled, key=lambda item: (-item[2], item[0]))[:quota]
    return shuffled[:quota]


def _split_groups(chosen, rng, chase_target):
    """Lottery split keeping the chase arm within the day's quota.

    Both arms are drawn from the same lottery, so including waiting tickets does
    not bias which tickets get chased; it only fills the control arm.
    """
    shuffled = list(chosen)
    rng.shuffle(shuffled)
    chase_size = min(len(shuffled), chase_target)
    return [
        (ref, features, probability, CHASE if index < chase_size else WAIT)
        for index, (ref, features, probability) in enumerate(shuffled)
    ]


def create_list(conn, day, quota, actor):
    """Open the day's list once; concurrent or repeated submissions return the same list."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (CAMPAIGN_LOCK,))
    if load_list(conn, day) is not None:
        return list_view(conn, day)

    training = training_rows(conn, day)
    score, risk_source, model_name, evidence = build_scorer(training, SHORTAGE_MIN_TRAINING)

    scored = []
    for candidate in _candidates(conn, day):
        features = _feature_snapshot(conn, candidate["ref"], day)
        if features["missing_units"] <= 0:
            continue
        scored.append(
            (candidate["ref"], features, float(score({"features": features})))
        )

    if not scored:
        raise DomainError(409, "no unassigned shortage tickets are waiting")

    # A fitted risk model needs enough settled history and both outcomes; otherwise draw.
    policy = "risk" if risk_source == "model" else "lottery"
    seed = _draw_seed(day)
    rng = random.Random(seed)
    # Log about twice the chase capacity so a balanced split still yields `quota` chase tickets.
    enrolled = _select(scored, quota * 2, policy, rng)
    grouped = _split_groups(enrolled, rng, quota)

    chase_count = sum(group == CHASE for *_, group in grouped)
    cleared = sum(row["outcome"] == CLEARED for row in training)

    record = conn.execute(
        """
        INSERT INTO shortage_daily_list(
            day, quota, policy, draw_seed, training_sample, training_cleared,
            training_still_short, model_name, model_evidence, chase_count, wait_count, created_by
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (day) DO NOTHING
        RETURNING *
        """,
        (
            day, quota, policy, seed, len(training), cleared, len(training) - cleared,
            model_name, Jsonb(evidence), chase_count, len(grouped) - chase_count, actor,
        ),
    ).fetchone()
    if record is None:
        return list_view(conn, day)

    for ref, features, probability, group in grouped:
        assignment = conn.execute(
            """
            INSERT INTO shortage_assignment(
                list_day, loan_ref, trial_group, assigned_on, settle_on, features,
                features_at, missing_units, risk_probability, risk_source
            ) VALUES (%s,%s,%s,%s,%s,%s,now(),%s,%s,%s)
            RETURNING id
            """,
            (
                day, ref, group, day, day + timedelta(days=WINDOW_DAYS),
                Jsonb({key: features[key] for key in FEATURE_KEYS}),
                features["missing_units"], probability, risk_source,
            ),
        ).fetchone()
        if group == CHASE:
            conn.execute(
                """
                INSERT INTO shortage_outreach(assignment_id, dispatched_on, dispatched_by)
                VALUES (%s,%s,%s) ON CONFLICT (assignment_id) DO NOTHING
                """,
                (assignment["id"], day, actor),
            )
    return list_view(conn, day)


def dispatch_list(conn, day, actor):
    """Send the chase arm's list; safe to call repeatedly and never touches the wait arm."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (CAMPAIGN_LOCK,))
    if load_list(conn, day) is None:
        raise DomainError(404, "no shortage list exists for that date")
    for row in conn.execute(
        """
        SELECT a.id FROM shortage_assignment AS a
        LEFT JOIN shortage_outreach AS o ON o.assignment_id = a.id
        WHERE a.list_day = %s AND a.trial_group = %s AND o.id IS NULL
        ORDER BY a.id
        """,
        (day, CHASE),
    ).fetchall():
        conn.execute(
            """
            INSERT INTO shortage_outreach(assignment_id, dispatched_on, dispatched_by)
            VALUES (%s,%s,%s) ON CONFLICT (assignment_id) DO NOTHING
            """,
            (row["id"], day, actor),
        )
    return list_view(conn, day)


def outcome_rows(conn, as_of):
    """Every assignment with its group and its seven-day outcome as of `as_of`."""
    return conn.execute(
        f"""
        WITH {_CLEARANCE_CTE}
        SELECT a.id, a.loan_ref, a.list_day, a.trial_group, a.assigned_on, a.settle_on,
               a.risk_probability, a.risk_source, a.missing_units, a.features,
               (o.id IS NOT NULL) AS dispatched,
               CASE WHEN a.settle_on > %(cutoff)s THEN NULL
                    WHEN c.cleared_on BETWEEN a.assigned_on AND a.settle_on - 1
                    THEN 'cleared' ELSE 'still_short' END AS outcome,
               CASE WHEN a.settle_on > %(cutoff)s THEN NULL
                    WHEN c.cleared_on BETWEEN a.assigned_on AND a.settle_on - 1
                    THEN c.cleared_on ELSE NULL END AS cleared_on
        FROM shortage_assignment AS a
        LEFT JOIN clearance AS c USING (loan_ref)
        LEFT JOIN shortage_outreach AS o ON o.assignment_id = a.id
        ORDER BY a.list_day, a.id
        """,
        {"cutoff": as_of},
    ).fetchall()


def _groups(rows):
    summary = {}
    for group in (CHASE, WAIT):
        scoped = [row for row in rows if row["trial_group"] == group]
        settled = [row for row in scoped if row["outcome"] is not None]
        cleared = sum(row["outcome"] == CLEARED for row in settled)
        summary[group] = {
            "assigned": len(scoped),
            "dispatched": sum(row["dispatched"] for row in scoped),
            "never_dispatched": sum(not row["dispatched"] for row in scoped),
            "settled": len(settled),
            "pending": len(scoped) - len(settled),
            "cleared": cleared,
            "still_short": len(settled) - cleared,
            "clearance_rate": round(cleared / len(settled), 4) if settled else None,
        }
    return summary


def _comparison(groups):
    chase, wait = groups[CHASE], groups[WAIT]
    if not chase["settled"] or not wait["settled"]:
        return {
            "status": "incomplete",
            "detail": "both groups need tickets whose seven-day window has elapsed",
        }
    return {
        "status": "ready",
        "chase_clearance_rate": chase["clearance_rate"],
        "wait_clearance_rate": wait["clearance_rate"],
        "clearance_rate_difference": round(
            chase["clearance_rate"] - wait["clearance_rate"], 4
        ),
        "never_dispatched_are_counted": True,
    }


def list_view(conn, day, as_of=None):
    record = load_list(conn, day)
    if record is None:
        raise DomainError(404, "no shortage list exists for that date")
    rows = [row for row in outcome_rows(conn, as_of or date.today()) if row["list_day"] == day]
    groups = _groups(rows)
    return {
        "list": record,
        "assignments": rows,
        "groups": groups,
        "comparison": _comparison(groups),
    }


def campaign_report(conn, start=None, end=None, as_of=None):
    rows = [
        row for row in outcome_rows(conn, as_of or date.today())
        if (start is None or row["assigned_on"] >= start)
        and (end is None or row["assigned_on"] <= end)
    ]
    groups = _groups(rows)
    return {
        "window_days": WINDOW_DAYS,
        "from": start,
        "to": end,
        "groups": groups,
        "comparison": _comparison(groups),
        "training_rule": "settled waiting-group tickets whose seven-day window has elapsed",
        "scoring_rule": "feature snapshot recorded before group allocation",
        "never_dispatched_are_counted": True,
    }


def settle(conn, as_of):
    """Close out the campaign for `as_of` and report the head-to-head comparison.

    Outcomes are derived from the reconciliation ledger, so settling is
    idempotent: re-running it on the same day never changes a recorded result.
    """
    rows = outcome_rows(conn, as_of)
    matured = [row for row in rows if row["settle_on"] <= as_of]
    groups = _groups(matured)
    return {
        "as_of": as_of,
        "matured": len(matured),
        "pending": len(rows) - len(matured),
        "groups": groups,
        "comparison": _comparison(groups),
    }
