"""Request bodies and their validation rules."""
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from .database import CATEGORIES, CONDITIONS

EARLIEST_DATE = date(2000, 1, 1)  # same lower limit as the date pickers in the UI
MAX_ID = 2**63 - 1  # largest integer SQLite can store


def not_in_future(value: date) -> date:
    if value > date.today():
        raise ValueError("date cannot be in the future")
    return value


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PastDate = Annotated[date, Field(ge=EARLIEST_DATE), AfterValidator(not_in_future)]
RecordId = Annotated[int, Field(ge=1, le=MAX_ID)]
Category = Literal[tuple(CATEGORIES)]
Condition = Literal[tuple(CONDITIONS)]


class Asset(BaseModel):
    asset_name: Text
    category: Category
    serial_number: Text
    purchase_date: PastDate
    condition: Condition
    location: Text


class ConditionUpdate(BaseModel):
    condition: Condition


class AllocationCreate(BaseModel):
    asset_id: RecordId
    assigned_to: Text
    assigned_date: PastDate


class ReturnRecord(BaseModel):
    return_date: PastDate


Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=30,
                                            pattern=r"^[A-Za-z0-9_.]+$")]
Password = Annotated[str, StringConstraints(min_length=8, max_length=100)]


class Login(BaseModel):
    username: Text
    password: Annotated[str, StringConstraints(max_length=100)]


class UserCreate(BaseModel):
    username: Username
    full_name: Text
    password: Password
    role: Literal["admin", "staff"]


class TicketCreate(BaseModel):
    asset_id: RecordId
    issue: Text


class TicketClose(BaseModel):
    resolution: Text
    condition: Condition
