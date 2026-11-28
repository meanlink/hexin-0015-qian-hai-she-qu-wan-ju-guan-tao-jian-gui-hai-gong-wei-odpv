from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction

from .bookings import admit, schedule
from .circulation import checkout, shelf
from .loan_input import BookReturn, Checkout
from .receipts import inspect_kit, receipt_view
from .receipts_input import CountInput, RecoveryInput
from .recovery import recover

router = APIRouter(prefix="/library", tags=["Kit circulation and part counts"])


@router.get("/shelf")
def inventory(actor=Depends(allow("admin", "operator", "viewer"))):
    with transaction() as conn:
        return shelf(conn)


@router.post("/loans")
def lend(spec: Checkout, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return checkout(conn, spec)


@router.post("/loans/{ref}/reservation")
def reserve(ref: str, request: BookReturn, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return schedule(conn, ref, request.day)


@router.post("/loans/{ref}/arrive")
def receive(ref: str, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return admit(conn, ref)


@router.post("/loans/{ref}/inspection")
def inspect_parts(ref: str, request: CountInput, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return inspect_kit(conn, ref, request.counts, actor["username"])


@router.get("/loans/{ref}/receipt")
def receipt(ref: str, actor=Depends(allow("admin", "operator", "viewer"))):
    with transaction() as conn:
        return receipt_view(conn, ref)


@router.post("/loans/{ref}/recover")
def reconcile(ref: str, request: RecoveryInput, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return recover(conn, ref, request.component, request.quantity, actor["username"])
