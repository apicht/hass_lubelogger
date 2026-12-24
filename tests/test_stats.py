"""Tests for fuel economy and monthly spend."""

from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lubelogger.api import LubeLoggerApiError
from custom_components.lubelogger.const import (
    CONF_DISTANCE_UNIT,
    CONF_FUEL_ECONOMY_UNIT,
    CONF_URL,
    DISTANCE_UNIT_KILOMETERS,
    DISTANCE_UNIT_MILES,
    DOMAIN,
    FUEL_ECONOMY_L_100KM,
    FUEL_ECONOMY_MPG_UK,
    FUEL_ECONOMY_MPG_US,
)
from custom_components.lubelogger.stats import (
    calculate_fuel_economy,
    convert_fuel_economy,
    sum_month,
)

NOW = "2026-12-24 12:00:00+00:00"


def _fill(
    day: str,
    odometer: int,
    fuel: float,
    per_hundred: float,
    *,
    full: bool = True,
    missed: bool = False,
    cost: float = 0,
) -> dict[str, Any]:
    """Return a gas record shaped like LubeLogger's culture-invariant JSON."""
    return {
        "date": day,
        "odometer": odometer,
        "fuelConsumed": fuel,
        "fuelEconomy": per_hundred,
        "isFillToFull": full,
        "missedFuelUp": missed,
        "cost": cost,
    }


# 300 miles on 40 l, then 200 miles on 30 l, half of it from a partial fill.
FILLS = [
    _fill("2026-11-01", 1000, 45, 0, cost=80),
    _fill("2026-11-15", 1300, 40, 100 / (300 / 40), cost=70),
    _fill("2026-12-05", 1400, 15, 0, full=False, cost=25.5),
    _fill("2026-12-18", 1500, 15, 100 / (200 / 30), cost=26.25),
]


async def _setup(
    hass: HomeAssistant, options: dict[str, Any] | None = None
) -> MockConfigEntry:
    """Set up an entry with the distance unit in miles."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={
            CONF_URL: "https://lubelogger.example",
            CONF_USERNAME: "user",
            CONF_PASSWORD: "pass",
        },
        options={CONF_DISTANCE_UNIT: DISTANCE_UNIT_MILES, **(options or {})},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


def _state(hass: HomeAssistant, key: str) -> State:
    """Return the state of vehicle 1's sensor with the given key."""
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"1_{key}")
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state


def test_partial_fills_count_towards_the_average() -> None:
    """The latest figure is the server's; the average spans every fill."""
    economy = calculate_fuel_economy(FILLS)

    assert economy.latest == pytest.approx(200 / 30)
    assert economy.average == pytest.approx(500 / 70)


def test_a_trailing_partial_fill_keeps_the_last_full_figure() -> None:
    """A partial fill reports 0, which must not replace the real figure."""
    economy = calculate_fuel_economy(FILLS[:3])

    assert economy.latest == pytest.approx(300 / 40)
    assert economy.latest_record == FILLS[1]


def test_a_missed_fill_is_left_out_of_the_average() -> None:
    """Distance across a missed fill cannot be matched to the fuel used."""
    economy = calculate_fuel_economy(
        [*FILLS, _fill("2026-12-20", 2500, 40, 0, missed=True)]
    )

    assert economy.latest == pytest.approx(200 / 30)
    assert economy.average == pytest.approx(500 / 70)


@pytest.mark.parametrize("records", [[], FILLS[:1]])
def test_too_few_fills_give_no_figure(records: list[dict[str, Any]]) -> None:
    """One fill-up has no earlier odometer reading to compare against."""
    economy = calculate_fuel_economy(records)

    assert economy.latest is None
    assert economy.average is None


@pytest.mark.parametrize(
    ("distance_unit", "economy_unit", "expected"),
    [
        (DISTANCE_UNIT_MILES, FUEL_ECONOMY_MPG_UK, 45.46),
        (DISTANCE_UNIT_MILES, FUEL_ECONOMY_MPG_US, 10),
        (DISTANCE_UNIT_MILES, FUEL_ECONOMY_L_100KM, 6.2137),
        (DISTANCE_UNIT_KILOMETERS, FUEL_ECONOMY_L_100KM, 10),
        (DISTANCE_UNIT_KILOMETERS, FUEL_ECONOMY_MPG_UK, 28.2475),
    ],
)
def test_unit_conversion(
    distance_unit: str, economy_unit: str, expected: float
) -> None:
    """Ten distance units per unit of fuel, shown each way."""
    assert convert_fuel_economy(10, distance_unit, economy_unit) == pytest.approx(
        expected, abs=1e-3
    )


def test_sum_month_matches_year_as_well_as_month() -> None:
    """Records from the same month last year, or either side, are ignored."""
    records = [
        {"date": "2025-12-10", "cost": 1},
        {"date": "2026-11-30", "cost": 2},
        {"date": "2026-12-01", "cost": 4},
        {"date": "2026-12-31", "cost": 8},
        {"date": "2027-01-01", "cost": 16},
    ]
    assert sum_month(records, date(2026, 12, 1)) == 12


async def test_uk_install_defaults_to_uk_mpg(
    hass: HomeAssistant, mock_api: AsyncMock
) -> None:
    """Miles with a GBP currency means liters and imperial gallons."""
    hass.config.currency = "GBP"
    mock_api.get_gas_records.return_value = FILLS

    await _setup(hass)

    state = _state(hass, "fuel_economy")
    assert float(state.state) == pytest.approx(200 / (30 / 4.546), abs=0.01)
    assert state.attributes["unit_of_measurement"] == "mpg"
    assert state.attributes["last_date"] == "2026-12-18"
    average = _state(hass, "average_fuel_economy")
    assert float(average.state) == pytest.approx(500 / (70 / 4.546), abs=0.01)


async def test_other_miles_installs_default_to_us_mpg(
    hass: HomeAssistant, mock_api: AsyncMock
) -> None:
    """Without a British locale, miles are paired with US gallons."""
    hass.config.currency = "USD"
    hass.config.country = "US"
    mock_api.get_gas_records.return_value = FILLS

    await _setup(hass)

    assert float(_state(hass, "fuel_economy").state) == pytest.approx(6.67, abs=0.01)


async def test_chosen_unit_wins(hass: HomeAssistant, mock_api: AsyncMock) -> None:
    """A stored unit overrides the locale guess."""
    hass.config.currency = "GBP"
    mock_api.get_gas_records.return_value = FILLS

    await _setup(hass, {CONF_FUEL_ECONOMY_UNIT: FUEL_ECONOMY_L_100KM})

    assert _state(hass, "fuel_economy").attributes["unit_of_measurement"] == "L/100 km"


async def test_options_flow_stores_the_unit(
    hass: HomeAssistant, mock_api: AsyncMock
) -> None:
    """Saving the form keeps both units."""
    entry = await _setup(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_DISTANCE_UNIT: DISTANCE_UNIT_MILES,
            CONF_FUEL_ECONOMY_UNIT: FUEL_ECONOMY_MPG_UK,
        },
    )
    await hass.async_block_till_done()

    assert entry.options[CONF_FUEL_ECONOMY_UNIT] == FUEL_ECONOMY_MPG_UK
    assert entry.options[CONF_DISTANCE_UNIT] == DISTANCE_UNIT_MILES


async def test_electric_vehicles_show_distance_per_kwh(
    hass: HomeAssistant, mock_api: AsyncMock, vehicle_list: list[dict[str, Any]]
) -> None:
    """An EV's figure is not converted as though kWh were liters."""
    hass.config.currency = "GBP"
    vehicle_list[0]["isElectric"] = True
    mock_api.get_gas_records.return_value = FILLS

    await _setup(hass)

    state = _state(hass, "fuel_economy")
    assert float(state.state) == pytest.approx(200 / 30, abs=0.01)
    assert state.attributes["unit_of_measurement"] == "mi/kWh"


async def test_hour_based_vehicles_have_no_economy(
    hass: HomeAssistant, mock_api: AsyncMock, vehicle_list: list[dict[str, Any]]
) -> None:
    """Engine hours are not a distance."""
    vehicle_list[0]["useHours"] = True
    mock_api.get_gas_records.return_value = FILLS

    await _setup(hass)

    assert _state(hass, "fuel_economy").state == STATE_UNKNOWN


@pytest.mark.freeze_time(NOW)
async def test_monthly_spend_and_breakdown(
    hass: HomeAssistant, mock_api: AsyncMock
) -> None:
    """Only this month counts, even if the server ignores startDate."""
    await hass.config.async_set_time_zone("Europe/London")
    costs = {"service": 100, "repair": 0, "upgrade": 10.1, "tax": 20.2}
    mock_api.get_gas_records.return_value = FILLS
    mock_api.get_cost_records.side_effect = lambda _id, category, _start: [
        {"date": "2026-12-02", "cost": costs[category]},
        {"date": "2026-11-30", "cost": 5},
        {"date": "2026-10-02", "cost": 999},
    ]

    await _setup(hass)

    state = _state(hass, "monthly_spend")
    assert float(state.state) == pytest.approx(182.05)
    assert {k: state.attributes[k] for k in ("gas", *costs)} == {"gas": 51.75, **costs}
    assert state.attributes["last_reset"] == "2026-12-01T00:00:00+00:00"
    mock_api.get_cost_records.assert_any_call(1, "tax", "2026-11-01")

    last = _state(hass, "last_month_spend")
    assert float(last.state) == pytest.approx(170)
    assert last.attributes["gas"] == 150
    assert last.attributes["service"] == 5
    assert "state_class" not in last.attributes


@pytest.mark.freeze_time("2027-01-05 12:00:00+00:00")
async def test_last_month_in_january_is_december(
    hass: HomeAssistant, mock_api: AsyncMock
) -> None:
    """Last month crosses the year boundary."""
    mock_api.get_gas_records.return_value = FILLS

    await _setup(hass)

    assert float(_state(hass, "monthly_spend").state) == 0
    assert float(_state(hass, "last_month_spend").state) == pytest.approx(51.75)


@pytest.mark.freeze_time(NOW)
async def test_a_month_without_records_is_zero(
    hass: HomeAssistant, mock_api: AsyncMock
) -> None:
    """Nothing spent is a real reading, not an unknown one."""
    await _setup(hass)

    assert float(_state(hass, "monthly_spend").state) == 0


async def test_a_failed_category_gives_no_total(
    hass: HomeAssistant, mock_api: AsyncMock
) -> None:
    """A partial total would look valid, so none is shown; the rest still works."""
    mock_api.get_gas_records.return_value = FILLS
    mock_api.get_cost_records.side_effect = LubeLoggerApiError("boom")

    await _setup(hass)

    assert _state(hass, "monthly_spend").state == STATE_UNKNOWN
    assert _state(hass, "fuel_economy").state != STATE_UNKNOWN
    assert _state(hass, "last_reported_odometer").state != STATE_UNKNOWN
