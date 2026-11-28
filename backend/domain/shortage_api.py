from datetime import date

from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction

from .shortage import campaign_report, create_list, dispatch_list, list_view, settle
from .shortage_input import SettlementRequest, ShortageListRequest

router = APIRouter(prefix="/shortage", tags=["Shortage outreach campaign"])


@router.post("/lists/{day}")
def open_list(day: date, request: ShortageListRequest, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return create_list(conn, day, request.quota, actor["username"])


@router.get("/lists/{day}")
def read_list(
    day: date,
    as_of: date | None = Query(None),
    actor=Depends(allow("admin", "operator", "viewer")),
):
    with transaction() as conn:
        return list_view(conn, day, as_of)


@router.post("/lists/{day}/dispatch")
def dispatch(day: date, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return dispatch_list(conn, day, actor["username"])


@router.post("/settle")
def settle_due(request: SettlementRequest, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return settle(conn, request.as_of or date.today())


@router.get("/report")
def report(
    start: date | None = Query(None),
    end: date | None = Query(None),
    as_of: date | None = Query(None),
    actor=Depends(allow("admin", "operator", "viewer")),
):
    with transaction() as conn:
        return campaign_report(conn, start, end, as_of)
