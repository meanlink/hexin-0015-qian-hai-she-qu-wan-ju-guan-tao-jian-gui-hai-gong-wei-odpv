from datetime import date

from pydantic import BaseModel, Field


class ShortageListRequest(BaseModel):
    quota: int = Field(
        ge=1, le=100,
        description="How many shortage tickets the librarians can work on that day",
    )


class SettlementRequest(BaseModel):
    as_of: date | None = Field(
        default=None,
        description="Settle every assignment whose seven-day window ended by this date",
    )
