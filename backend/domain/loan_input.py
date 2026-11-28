from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class Checkout(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    ref: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z0-9-]+$")
    kit_code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z0-9-]+$")
    member_code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z0-9-]+$")
    due_on: date


class BookReturn(BaseModel):
    day: date
