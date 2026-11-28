from core.errors import DomainError

from .bench import active_count, bookable_window
from .bench_views import inspect_window


def apply_staffing(conn, day, change, reviewer):
    current = bookable_window(conn, day)
    basis = conn.execute(
        """
        SELECT 1 FROM projected_day WHERE projection_id=%s AND day=%s
        """,
        (change.projection_id, day),
    ).fetchone()
    if not basis:
        raise DomainError(409, "staffing projection must cover the selected workbench day")
    if change.minutes // current["minutes_per_check"] < max(1, active_count(conn, day)):
        raise DomainError(409, "revised staffing would strand booked or checked-in kits")
    conn.execute(
        """
        INSERT INTO bench_staffing_revision(day,basis_projection,previous_minutes,new_minutes,planned_by)
        VALUES (%s,%s,%s,%s,%s)
        """,
        (day, change.projection_id, current["staffing_minutes"], change.minutes, reviewer),
    )
    conn.execute("UPDATE bench_window SET staffing_minutes=%s WHERE day=%s", (change.minutes, day))
    return inspect_window(conn, day)
