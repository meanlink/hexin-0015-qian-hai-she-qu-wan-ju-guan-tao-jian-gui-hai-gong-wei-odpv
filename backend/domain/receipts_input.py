from typing import Annotated

from pydantic import BaseModel, Field

Quantity = Annotated[int, Field(ge=0, le=100)]
Component = Annotated[str, Field(min_length=1, max_length=40)]


class CountInput(BaseModel):
    counts: dict[Component, Quantity] = Field(min_length=1, max_length=24)


class RecoveryInput(BaseModel):
    component: Component
    quantity: int = Field(ge=1, le=100)
