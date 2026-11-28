from psycopg.types.json import Jsonb

from core.errors import DomainError

from .arrival_model import build_projection
from .calendar import horizons, operating_history


def run_projection(conn, first_day, horizon):
    windows = horizons(conn, first_day, horizon)
    observed, exclusions = operating_history(conn, first_day)
    outputs, evidence = build_projection(observed, windows)
    record = conn.execute(
        """
        INSERT INTO bench_projection(first_day,horizon,history_until,evidence)
        VALUES (%s,%s,%s,%s) RETURNING id
        """,
        (first_day, horizon, observed[-1][0], Jsonb({**evidence, **exclusions})),
    ).fetchone()
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO projected_day(projection_id,day,mean_arrivals,planning_load,capacity)
            VALUES (%s,%s,%s,%s,%s)
            """,
            [(record["id"], *row) for row in outputs],
        )
    return {"projection_id": record["id"], "scheduled_days": len(outputs)}


def read_projection(conn, projection_id):
    record = conn.execute("SELECT * FROM bench_projection WHERE id=%s", (projection_id,)).fetchone()
    if record is None:
        raise DomainError(404, "unknown workbench projection")
    dates = conn.execute(
        """
        SELECT day,mean_arrivals,planning_load,capacity,greatest(planning_load-capacity,0) AS slot_gap
        FROM projected_day WHERE projection_id=%s ORDER BY day
        """,
        (projection_id,),
    ).fetchall()
    return {**record, "days": dates}
