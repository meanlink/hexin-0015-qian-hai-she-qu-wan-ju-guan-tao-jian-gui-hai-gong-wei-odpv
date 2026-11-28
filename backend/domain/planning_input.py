from datetime import date

from pydantic import BaseModel, Field


class ProjectionRequest(BaseModel):
    first_day: date
    horizon: int = Field(ge=1, le=14)


class StaffingPlan(BaseModel):
    projection_id: int = Field(ge=1)
    minutes: int = Field(ge=5, le=720)


class WindowDraft(BaseModel):
    holiday: bool = False
    staffing_minutes: int = Field(ge=0, le=720)
    minutes_per_check: int = Field(ge=5, le=120)
