from datetime import date

from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.jobs import enqueue

from .bench import publish_window
from .bench_views import close_window, inspect_window
from .calendar import horizons
from .planning_input import ProjectionRequest, StaffingPlan, WindowDraft
from .projections import read_projection
from .staffing import apply_staffing

router = APIRouter(prefix="/bench", tags=["Inspection bench capacity"])


@router.post("/windows/{day}")
def publish(day: date, draft: WindowDraft, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return publish_window(conn, day, draft)


@router.get("/windows/{day}")
def window(day: date, actor=Depends(allow("admin", "operator", "viewer"))):
    with transaction() as conn:
        return inspect_window(conn, day)


@router.post("/windows/{day}/close")
def close(day: date, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return close_window(conn, day)


@router.post("/projections")
def project(request: ProjectionRequest, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        horizons(conn, request.first_day, request.horizon)
        return enqueue(conn, "forecast_return_bench", request.model_dump(mode="json"))


@router.get("/projections/{projection_id}")
def projection(projection_id: int, actor=Depends(allow("admin", "operator", "viewer"))):
    with transaction() as conn:
        return read_projection(conn, projection_id)


@router.patch("/windows/{day}/staffing")
def change_staffing(day: date, change: StaffingPlan, actor=Depends(allow("admin"))):
    with transaction() as conn:
        return apply_staffing(conn, day, change, actor["username"])
