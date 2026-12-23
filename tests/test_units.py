"""Unit tests for the validation rules, without the API or database."""
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from backend.schemas import AllocationCreate, not_in_future


def test_not_in_future_accepts_today():
    assert not_in_future(date.today()) == date.today()


def test_not_in_future_rejects_tomorrow():
    with pytest.raises(ValueError):
        not_in_future(date.today() + timedelta(days=1))


def test_staff_name_is_trimmed():
    data = AllocationCreate(asset_id=1, assigned_to="  Asha  ", assigned_date=date.today())
    assert data.assigned_to == "Asha"


def test_blank_staff_name_is_rejected():
    with pytest.raises(ValidationError):
        AllocationCreate(asset_id=1, assigned_to="   ", assigned_date=date.today())
