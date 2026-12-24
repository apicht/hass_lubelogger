"""Choose which reminders to show after LubeLogger's own next reminder."""

from __future__ import annotations

from datetime import date
from typing import Any

# Most pressing first. Anything unrecognised sorts with NotUrgent.
_URGENCY_ORDER = {"PastDue": 0, "VeryUrgent": 1, "Urgent": 2}
_NOT_URGENT = 3


def following_reminders(
    reminders: list[dict[str, Any]], next_reminder: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """Return every reminder except the next one, most pressing first.

    LubeLogger's next reminder is only the soonest by date and never an overdue
    one, so overdue reminders and those close on distance lead this list.
    """
    next_id = str(next_reminder.get("id")) if next_reminder else None
    return sorted(
        (reminder for reminder in reminders if str(reminder.get("id")) != next_id),
        key=_sort_key,
    )


def _sort_key(reminder: dict[str, Any]) -> tuple[int, date, float]:
    """Order by urgency, then due date, then distance left."""
    # "metric" becomes whichever of date or distance is closest, so prefer the
    # one the user chose. A distance-only reminder's date means nothing.
    metric = reminder.get("userMetric") or reminder.get("metric")
    due_date = date.max
    if metric != "Odometer" and reminder.get("dueDate"):
        due_date = date.fromisoformat(str(reminder["dueDate"])[:10])

    distance = float("inf")
    if metric != "Date" and reminder.get("dueDistance") not in (None, ""):
        distance = float(reminder["dueDistance"])

    urgency = _URGENCY_ORDER.get(str(reminder.get("urgency")), _NOT_URGENT)
    return urgency, due_date, distance
