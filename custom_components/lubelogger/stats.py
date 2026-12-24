"""Fuel economy and monthly spend figures derived from LubeLogger records."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from .const import (
    DISTANCE_UNIT_KILOMETERS,
    FUEL_ECONOMY_L_100KM,
    FUEL_ECONOMY_MPG_UK,
)

KM_PER_MILE = 1.609344
# LubeLogger's own rounding of 4.54609, used so both show the same figure.
LITERS_PER_UK_GALLON = 4.546


@dataclass(frozen=True)
class FuelEconomy:
    """Distance travelled per unit of fuel, in LubeLogger's stored units."""

    latest: float | None = None
    average: float | None = None
    latest_record: Mapping[str, Any] | None = None


def _number(value: Any) -> float:
    """Return a record field as a float, treating a missing one as zero."""
    return float(value or 0)


def calculate_fuel_economy(records: Iterable[Mapping[str, Any]]) -> FuelEconomy:
    """Return the latest and average economy for chronologically ordered records.

    LubeLogger has already worked out each fill-up's economy, including partial
    and missed fill-ups and EV state of charge. Called without its MPG flags it
    reports fuel used per 100 units of distance, or 0 where a record has no
    figure of its own. The average repeats GasHelper.GetAverageGasMileage, so it
    matches the one shown in LubeLogger.
    """
    latest: float | None = None
    latest_record: Mapping[str, Any] | None = None
    total_distance = 0.0
    total_fuel = 0.0
    previous_odometer = 0.0

    for index, record in enumerate(records):
        odometer = _number(record.get("odometer"))
        per_hundred = _number(record.get("fuelEconomy"))
        distance = max(odometer - previous_odometer, 0) if index else 0
        if odometer:
            previous_odometer = odometer

        if per_hundred > 0:
            latest = 100 / per_hundred
            latest_record = record

        # Partial fill-ups have no figure of their own but still count.
        deferred = not record.get("missedFuelUp") and (
            not record.get("isFillToFull") or not odometer
        )
        if per_hundred > 0 or deferred:
            total_distance += distance
            total_fuel += _number(record.get("fuelConsumed"))

    average = (
        total_distance / total_fuel if total_distance > 0 and total_fuel > 0 else None
    )
    return FuelEconomy(latest, average, latest_record)


def convert_fuel_economy(
    distance_per_fuel: float | None, distance_unit: str, economy_unit: str
) -> float | None:
    """Convert stored-unit economy to MPG or L/100 km."""
    if not distance_per_fuel:
        return None

    is_metric = distance_unit == DISTANCE_UNIT_KILOMETERS
    if economy_unit == FUEL_ECONOMY_L_100KM:
        km_per_liter = distance_per_fuel * (1 if is_metric else KM_PER_MILE)
        return 100 / km_per_liter

    miles_per_fuel = distance_per_fuel / (KM_PER_MILE if is_metric else 1)
    if economy_unit == FUEL_ECONOMY_MPG_UK:
        return miles_per_fuel * LITERS_PER_UK_GALLON
    return miles_per_fuel


def sum_month(records: Iterable[Mapping[str, Any]], month_start: date) -> float:
    """Return the total cost of the records dated in the given month."""
    return sum(
        _number(record.get("cost"))
        for record in records
        if (day := date.fromisoformat(str(record.get("date"))[:10])).year
        == month_start.year
        and day.month == month_start.month
    )
