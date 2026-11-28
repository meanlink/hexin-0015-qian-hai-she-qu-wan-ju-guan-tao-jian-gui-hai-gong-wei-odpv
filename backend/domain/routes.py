from fastapi import APIRouter

from .bench_api import router as bench
from .loans_api import router as library
from .shortage_api import router as shortage

router = APIRouter()
router.include_router(bench)
router.include_router(library)
router.include_router(shortage)
