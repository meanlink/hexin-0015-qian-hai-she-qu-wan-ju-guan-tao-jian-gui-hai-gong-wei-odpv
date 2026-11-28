from datetime import date

from core.errors import DomainError

from .projections import run_projection


def run(conn, kind, payload):
    if kind == "forecast_return_bench":
        return run_projection(conn, date.fromisoformat(payload["first_day"]), payload["horizon"])
    raise DomainError(422, "unsupported library workbench task")
