"""Tests for the reminders shown after LubeLogger's next reminder."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from custom_components.lubelogger.api import LubeLoggerApiError, LubeLoggerAuthError
from custom_components.lubelogger.reminders import following_reminders

from .test_sensor import _setup

SECOND = "sensor.2022_ford_kuga_second_reminder"
THIRD = "sensor.2022_ford_kuga_third_reminder"
NEXT = "sensor.2022_ford_kuga_next_reminder"


def _reminder(
    reminder_id: int,
    due_date: str = "2027-06-01",
    urgency: str = "NotUrgent",
    metric: str = "Date",
    distance: int = 0,
) -> dict[str, Any]:
    """Return a reminder as LubeLogger sends it in culture-invariant mode."""
    return {
        "id": reminder_id,
        "description": f"Reminder {reminder_id}",
        "urgency": urgency,
        "metric": metric,
        "userMetric": metric,
        "dueDate": due_date,
        "dueOdometer": 0,
        "dueDays": 10,
        "dueDistance": distance,
        "tags": "",
    }


def _ids(reminders: list[dict[str, Any]]) -> list[int]:
    return [reminder["id"] for reminder in reminders]


def test_next_is_left_out_and_the_rest_are_in_date_order() -> None:
    """The next reminder must not be repeated, whatever order it arrives in."""
    first = _reminder(1, "2027-01-27")
    rest = [_reminder(2, "2027-09-01"), first, _reminder(3, "2027-04-21")]
    assert _ids(following_reminders(rest, first)) == [3, 2]


def test_id_type_does_not_matter() -> None:
    """An id sent as text in one response still matches a number in the other."""
    assert following_reminders([_reminder(1)], {"id": "1"}) == []


def test_overdue_then_urgent_come_before_an_earlier_date() -> None:
    """LubeLogger never picks an overdue reminder as next, so show it here."""
    reminders = [
        _reminder(1, "2027-02-01"),
        _reminder(2, "2028-01-01", "Urgent", "Both", 40),
        _reminder(3, "2027-12-01", "VeryUrgent", "Both", 5),
        _reminder(4, "2026-11-01", "PastDue"),
    ]
    assert _ids(following_reminders(reminders, None)) == [4, 3, 2, 1]


def test_distance_only_reminders_ignore_their_placeholder_date() -> None:
    """A distance-only reminder still carries a date, which means nothing."""
    reminders = [
        _reminder(1, "0001-01-01", metric="Odometer", distance=5000),
        _reminder(2, "0001-01-01", metric="Odometer", distance=900),
        _reminder(3, "2027-06-01"),
    ]
    assert _ids(following_reminders(reminders, None)) == [3, 2, 1]


async def test_sensors_show_the_second_and_third(
    hass: HomeAssistant, mock_api: AsyncMock, vehicle_info: list[dict[str, Any]]
) -> None:
    """Each sensor carries its reminder's name and details."""
    reminders = [_reminder(i, f"2027-0{i}-01") for i in (1, 2, 3, 4)]
    vehicle_info[0]["nextReminder"] = reminders[0]
    mock_api.get_reminders.return_value = reminders
    await _setup(hass)

    assert hass.states.get(NEXT).state == "Reminder 1"
    assert hass.states.get(SECOND).state == "Reminder 2"
    assert hass.states.get(SECOND).attributes["due_date"] == "2027-02-01"
    assert hass.states.get(THIRD).state == "Reminder 3"
    assert hass.states.get(THIRD).attributes["reminder_id"] == 3


async def test_too_few_reminders_are_unknown(
    hass: HomeAssistant, mock_api: AsyncMock, vehicle_info: list[dict[str, Any]]
) -> None:
    """A vehicle with one reminder has nothing for the other two."""
    vehicle_info[0]["nextReminder"] = _reminder(1)
    mock_api.get_reminders.return_value = [_reminder(1)]
    await _setup(hass)

    assert hass.states.get(SECOND).state == STATE_UNKNOWN
    assert hass.states.get(THIRD).state == STATE_UNKNOWN


@pytest.mark.parametrize(
    "result",
    [
        {"side_effect": LubeLoggerApiError("boom")},
        {"side_effect": LubeLoggerAuthError("no access")},
        {"return_value": {"a": "shape"}},
    ],
    ids=["api_error", "auth_error", "unexpected_shape"],
)
async def test_failure_keeps_the_next_reminder(
    hass: HomeAssistant,
    mock_api: AsyncMock,
    vehicle_info: list[dict[str, Any]],
    result: dict[str, Any],
) -> None:
    """The extra request must never cost the sensors that already worked."""
    vehicle_info[0]["nextReminder"] = _reminder(1)
    mock_api.get_reminders.configure_mock(**result)
    await _setup(hass)

    assert hass.states.get(NEXT).state == "Reminder 1"
    assert hass.states.get(SECOND).state == STATE_UNKNOWN
