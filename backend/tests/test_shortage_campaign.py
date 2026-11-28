import os
from datetime import date, timedelta

import pytest

os.environ.setdefault("PROJECT_ID", "hexin-test")
os.environ.setdefault("JWT_SECRET", "test-secret-value-0123456789abcdef")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")

pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"),
    reason="DATABASE_URL is required to exercise the shortage campaign",
)

WINDOW = timedelta(days=7)
COMPONENTS = (("a", 4), ("b", 2))


def _db():
    from core.db import transaction

    return transaction()


@pytest.fixture()
def clean():
    from core.bootstrap import migrate

    migrate()
    with _db() as conn:
        conn.execute(
            "TRUNCATE shortage_outreach, shortage_assignment, shortage_daily_list CASCADE"
        )
        conn.execute(
            "TRUNCATE shortage_recovery, component_count, return_receipt, "
            "bench_booking, kit_loan CASCADE"
        )
        conn.execute("TRUNCATE play_kit, kit_manifest, bench_window CASCADE")


def add_shortage(conn, ref, inspected, found, recoveries=()):
    conn.execute("INSERT INTO play_kit(code,title,purpose) VALUES (%s,'t','p')", (ref,))
    for name, quantity in COMPONENTS:
        conn.execute(
            "INSERT INTO kit_manifest(kit_code,component,required) VALUES (%s,%s,%s)",
            (ref, name, quantity),
        )
    conn.execute(
        "INSERT INTO kit_loan(ref,kit_code,member_code,due_on,lent_at,state) "
        "VALUES (%s,%s,'M',%s,%s,'shortage')",
        (ref, ref, inspected, inspected),
    )
    conn.execute(
        "INSERT INTO bench_window(day,staffing_minutes,minutes_per_check,state) "
        "VALUES (%s,60,15,'open') ON CONFLICT DO NOTHING",
        (inspected,),
    )
    booking = conn.execute(
        "INSERT INTO bench_booking(loan_ref,day,state) VALUES (%s,%s,'served') RETURNING id",
        (ref, inspected),
    ).fetchone()["id"]
    conn.execute(
        "INSERT INTO return_receipt(loan_ref,booking_id,checked_by,inspected_at) "
        "VALUES (%s,%s,'op',%s)",
        (ref, booking, inspected),
    )
    for name, quantity in COMPONENTS:
        conn.execute(
            "INSERT INTO component_count(loan_ref,component,expected,received) "
            "VALUES (%s,%s,%s,%s)",
            (ref, name, quantity, found[name]),
        )
    for when, name, quantity in recoveries:
        conn.execute(
            "INSERT INTO shortage_recovery(loan_ref,component,quantity,reconciled_by,reconciled_at) "
            "VALUES (%s,%s,%s,'op',%s)",
            (ref, name, quantity, when),
        )


def seed_history(conn, day, cleared):
    """Seed a past waiting-group list of ten tickets, the first `cleared` of which were cleared."""
    conn.execute(
        """
        INSERT INTO shortage_daily_list(day,quota,policy,draw_seed,training_sample,training_cleared,
            training_still_short,model_name,model_evidence,chase_count,wait_count,created_by)
        VALUES (%s,10,'lottery',1,0,0,0,'laplace_prior','{}'::jsonb,0,10,'seed')
        """,
        (day,),
    )
    for index in range(10):
        ref = f"TRAIN-{index:02d}"
        recovered = ((day + timedelta(days=3), "a", 1),) if index < cleared else ()
        add_shortage(conn, ref, day - timedelta(days=4), {"a": 3, "b": 2}, recovered)
        conn.execute(
            """
            INSERT INTO shortage_assignment(list_day,loan_ref,trial_group,assigned_on,settle_on,
                features,features_at,missing_units,risk_probability,risk_source)
            VALUES (%s,%s,'wait',%s,%s,%s,now(),1,0.5,'laplace_prior')
            """,
            (
                day, ref, day, day + WINDOW,
                '{"missing_units": 1, "missing_components": 1, "missing_ratio": 0.17, '
                '"age_days": 4, "partial_recoveries": 0}',
            ),
        )


def test_small_sample_draws_then_ranks_risk(clean):
    from domain.shortage import create_list
    from domain.shortage_model import build_scorer

    with _db() as conn:
        for index in range(4):
            add_shortage(conn, f"SMALL-{index}", date(2026, 11, 1), {"a": 3, "b": 2})
    with _db() as conn:
        listing = create_list(conn, date(2026, 11, 5), 10, "op")
    assert listing["list"]["policy"] == "lottery"
    assert listing["list"]["model_name"] == "laplace_prior"

    with _db() as conn:
        seed_history(conn, date(2026, 10, 1), cleared=6)
        for index in range(4):
            add_shortage(conn, f"LATER-{index}", date(2026, 11, 1), {"a": 3, "b": 2})
        listing = create_list(conn, date(2026, 11, 6), 2, "op")
    assert listing["list"]["policy"] == "risk"
    assert listing["list"]["model_name"] == "logistic_regression"
    assert listing["list"]["chase_count"] == 2
    assert len(listing["assignments"]) == 4

    score, source, name, _ = build_scorer([], 10)
    assert source == "laplace_prior"
    assert 0.0 <= score({"features": {}}) <= 1.0


def test_retry_is_idempotent_and_never_regroups(clean):
    from domain.shortage import create_list, dispatch_list

    with _db() as conn:
        seed_history(conn, date(2026, 10, 1), cleared=6)
        for index in range(6):
            add_shortage(conn, f"TICK-{index}", date(2026, 11, 1), {"a": 4 - index % 4, "b": 2})

    with _db() as conn:
        first = create_list(conn, date(2026, 11, 5), 2, "alice")
    with _db() as conn:
        second = create_list(conn, date(2026, 11, 5), 1, "bob")
        dispatch_list(conn, date(2026, 11, 5), "bob")
        dispatch_list(conn, date(2026, 11, 5), "bob")

    assert [(a["id"], a["loan_ref"], a["trial_group"]) for a in first["assignments"]] == [
        (a["id"], a["loan_ref"], a["trial_group"]) for a in second["assignments"]
    ]
    assert first["list"]["quota"] == 2
    assert first["list"]["chase_count"] == 2
    assert first["list"]["wait_count"] > 0
    with _db() as conn:
        rows = conn.execute(
            "SELECT a.trial_group, count(o.id) AS sent FROM shortage_assignment AS a "
            "LEFT JOIN shortage_outreach AS o ON o.assignment_id=a.id "
            "WHERE a.list_day=%s GROUP BY a.trial_group",
            (date(2026, 11, 5),),
        ).fetchall()
    sent = {row["trial_group"]: row["sent"] for row in rows}
    assert sent["wait"] == 0
    assert sent["chase"] == first["list"]["chase_count"]


def test_both_arms_compared_after_seven_days_including_the_never_worked(clean):
    from domain.shortage import campaign_report, create_list, settle

    with _db() as conn:
        seed_history(conn, date(2026, 10, 1), cleared=6)
        for index in range(6):
            add_shortage(conn, f"TICK-{index}", date(2026, 11, 1), {"a": 3, "b": 2})
    with _db() as conn:
        listing = create_list(conn, date(2026, 11, 5), 2, "op")
    wait_ref = next(a["loan_ref"] for a in listing["assignments"] if a["trial_group"] == "wait")

    with _db() as conn:
        missing = conn.execute(
            "SELECT sum(expected-received) AS m FROM component_count WHERE loan_ref=%s",
            (wait_ref,),
        ).fetchone()["m"]
        conn.execute(
            "INSERT INTO shortage_recovery(loan_ref,component,quantity,reconciled_by,reconciled_at) "
            "VALUES (%s,'a',%s,'op',%s)",
            (wait_ref, missing, date(2026, 11, 9)),
        )
        report = campaign_report(conn, start=date(2026, 11, 5), as_of=date(2026, 11, 13))

    assert report["groups"]["chase"]["never_dispatched"] == 0
    assert report["groups"]["wait"]["never_dispatched"] == report["groups"]["wait"]["assigned"]
    assert report["groups"]["wait"]["cleared"] == 1
    assert report["comparison"]["never_dispatched_are_counted"] is True
    with _db() as conn:
        first = settle(conn, date(2026, 11, 13))
        second = settle(conn, date(2026, 11, 13))
    assert first == second


def test_wait_arm_cannot_be_dispatched_inside_the_window(clean):
    from domain.shortage import create_list

    with _db() as conn:
        seed_history(conn, date(2026, 10, 1), cleared=6)
        for index in range(4):
            add_shortage(conn, f"TICK-{index}", date(2026, 11, 1), {"a": 3, "b": 2})
    with _db() as conn:
        listing = create_list(conn, date(2026, 11, 5), 2, "op")
    wait = next(a for a in listing["assignments"] if a["trial_group"] == "wait")
    with pytest.raises(Exception):
        with _db() as conn:
            conn.execute(
                "INSERT INTO shortage_outreach(assignment_id,dispatched_on,dispatched_by) "
                "VALUES (%s,%s,'op')",
                (wait["id"], date(2026, 11, 6)),
            )


def test_concurrent_submissions_keep_one_list(clean):
    import threading

    from domain.shortage import create_list

    with _db() as conn:
        seed_history(conn, date(2026, 10, 1), cleared=6)
        for index in range(6):
            add_shortage(conn, f"TICK-{index}", date(2026, 11, 1), {"a": 3, "b": 2})

    results = {}

    def submit(tag):
        with _db() as conn:
            results[tag] = create_list(conn, date(2026, 11, 5), 2, tag)

    threads = [threading.Thread(target=submit, args=(tag,)) for tag in ("alice", "bob")]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]

    alice, bob = results["alice"], results["bob"]
    assert [(a["id"], a["loan_ref"], a["trial_group"]) for a in alice["assignments"]] == [
        (a["id"], a["loan_ref"], a["trial_group"]) for a in bob["assignments"]
    ]
    with _db() as conn:
        count = conn.execute(
            "SELECT count(*) AS c FROM shortage_daily_list WHERE day=%s",
            (date(2026, 11, 5),),
        ).fetchone()["c"]
        sent = conn.execute("SELECT count(*) AS c FROM shortage_outreach").fetchone()["c"]
    assert count == 1
    assert sent == alice["list"]["chase_count"]


def test_scoring_uses_pre_grouping_snapshot_only(clean):
    from domain.shortage import create_list, list_view

    with _db() as conn:
        seed_history(conn, date(2026, 10, 1), cleared=6)
        for index in range(4):
            add_shortage(conn, f"TICK-{index}", date(2026, 11, 1), {"a": 3, "b": 2})
    with _db() as conn:
        listing = create_list(conn, date(2026, 11, 5), 2, "op")
    target = listing["assignments"][0]
    with _db() as conn:
        before = list_view(conn, date(2026, 11, 5), as_of=date(2026, 11, 12))["assignments"]
        conn.execute(
            "INSERT INTO shortage_recovery(loan_ref,component,quantity,reconciled_by,reconciled_at) "
            "VALUES (%s,'a',99,'late',%s)",
            (target["loan_ref"], date(2026, 12, 20)),
        )
        after = list_view(conn, date(2026, 11, 5), as_of=date(2026, 12, 21))["assignments"]
    assert [(r["loan_ref"], r["outcome"]) for r in before] == [
        (r["loan_ref"], r["outcome"]) for r in after
    ]
    assert target["risk_probability"] == next(
        r["risk_probability"] for r in after if r["loan_ref"] == target["loan_ref"]
    )
