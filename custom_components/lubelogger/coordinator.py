"""DataUpdateCoordinator for LubeLogger."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    LubeLoggerApiClient,
    LubeLoggerApiError,
    LubeLoggerAuthError,
    LubeLoggerConnectionError,
)
from .const import API_COST_RECORDS, DEFAULT_SCAN_INTERVAL, DOMAIN
from .stats import calculate_fuel_economy, sum_month

_LOGGER = logging.getLogger(__name__)


class LubeLoggerDataUpdateCoordinator(DataUpdateCoordinator[dict[int, dict[str, Any]]]):
    """Class to manage fetching LubeLogger data.

    This coordinator fetches data from the LubeLogger API and provides it to
    all entities. It handles:
    - Fetching the list of vehicles
    - Fetching detailed info for each vehicle
    - Error handling and retry logic
    - Authentication failure detection
    """

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        client: LubeLoggerApiClient,
        config_entry: ConfigEntry,
    ) -> None:
        """Initialize the coordinator.

        Args:
            hass: Home Assistant instance.
            client: LubeLogger API client.
            config_entry: Config entry for this integration instance.
        """
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=DEFAULT_SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[int, dict[str, Any]]:
        """Fetch data from LubeLogger API.

        Returns:
            Dictionary mapping vehicle IDs to their data including:
            - Basic vehicle info (make, model, year, etc.)
            - Cost totals (service, repair, upgrade, tax, gas)
            - Last reported odometer
            - Next reminder info
            - Fuel economy, and this and last month's spend

        Raises:
            ConfigEntryAuthFailed: If authentication fails (triggers reauth).
            UpdateFailed: If data fetching fails (coordinator will retry).
        """
        try:
            # First, get list of all vehicles
            vehicles_list = await self.client.get_vehicles()

            # Then fetch detailed info for each vehicle
            data: dict[int, dict[str, Any]] = {}
            for vehicle in vehicles_list:
                # A vehicle we cannot identify is skipped rather than allowed
                # to raise, which would discard the other vehicles too.
                if not isinstance(vehicle, dict) or "id" not in vehicle:
                    _LOGGER.warning("Skipping malformed vehicle entry: %r", vehicle)
                    continue

                vehicle_id = vehicle["id"]
                try:
                    vehicle_info_response = await self.client.get_vehicle_info(vehicle_id)

                    # API returns a list with a single object, extract it
                    if isinstance(vehicle_info_response, list):
                        vehicle_info = (
                            vehicle_info_response[0] if vehicle_info_response else None
                        )
                    else:
                        vehicle_info = vehicle_info_response

                    # An empty or non-object response would otherwise raise a
                    # TypeError on the merge below, aborting the refresh for
                    # every other vehicle too.
                    if not isinstance(vehicle_info, dict):
                        _LOGGER.warning(
                            "Unexpected vehicle info response for vehicle %s: %r",
                            vehicle_id,
                            vehicle_info_response,
                        )
                        vehicle_info = {}

                    # Merge basic vehicle info with the stats from vehicle_info
                    # vehicle_info contains: vehicleData (nested), costs, counts, etc.
                    data[vehicle_id] = {
                        **vehicle,
                        **vehicle_info,
                    }

                    # Fetch gas records and store the last one for attributes
                    try:
                        gas_records = await self.client.get_gas_records(vehicle_id)
                        if not isinstance(gas_records, list):
                            _LOGGER.warning(
                                "Unexpected gas records response for vehicle %s: %r",
                                vehicle_id,
                                gas_records,
                            )
                        else:
                            if gas_records:
                                # Last record in the list is the most recent
                                data[vehicle_id]["lastGasRecord"] = gas_records[-1]
                            await self._async_add_stats(data[vehicle_id], gas_records)
                    except LubeLoggerApiError as err:
                        _LOGGER.warning(
                            "Failed to fetch gas records for vehicle %s: %s",
                            vehicle_id,
                            err,
                        )

                except LubeLoggerApiError as err:
                    # Log error but continue with other vehicles
                    _LOGGER.warning(
                        "Failed to fetch info for vehicle %s: %s", vehicle_id, err
                    )
                    # Include basic info even if detailed fetch fails
                    data[vehicle_id] = vehicle

            return data

        except LubeLoggerAuthError as err:
            # This will trigger reauthentication flow
            raise ConfigEntryAuthFailed("Authentication failed") from err
        except LubeLoggerConnectionError as err:
            raise UpdateFailed(f"Error communicating with API: {err}") from err
        except LubeLoggerApiError as err:
            raise UpdateFailed(f"Error fetching data: {err}") from err

    async def _async_add_stats(
        self, vehicle: dict[str, Any], gas_records: list[dict[str, Any]]
    ) -> None:
        """Add fuel economy and monthly spend to a vehicle's data.

        Each figure is left out if it cannot be worked out in full: a monthly
        total missing a category would look valid while being too low.
        """
        vehicle_id = vehicle["id"]

        # Hour-based vehicles have no distance to work economy out from.
        if not vehicle.get("useHours"):
            try:
                vehicle["fuelEconomy"] = calculate_fuel_economy(gas_records)
            except (AttributeError, TypeError, ValueError) as err:
                _LOGGER.warning(
                    "Could not calculate fuel economy for vehicle %s: %s",
                    vehicle_id,
                    err,
                )

        month_start: date = dt_util.now().date().replace(day=1)
        last_month_start = (month_start - timedelta(days=1)).replace(day=1)
        try:
            records = {"gas": gas_records}
            for category in API_COST_RECORDS:
                records[category] = await self.client.get_cost_records(
                    vehicle_id, category, last_month_start.isoformat()
                )
            vehicle.update(
                monthlySpend=_monthly_spend(records, month_start),
                lastMonthSpend=_monthly_spend(records, last_month_start),
            )
        except (LubeLoggerApiError, AttributeError, TypeError, ValueError) as err:
            _LOGGER.warning(
                "Could not calculate monthly spend for vehicle %s: %s",
                vehicle_id,
                err,
            )


def _monthly_spend(
    records: dict[str, list[dict[str, Any]]], month_start: date
) -> dict[str, Any]:
    """Return one month's total spend and its breakdown by category."""
    breakdown = {
        category: round(sum_month(category_records, month_start), 2)
        for category, category_records in records.items()
    }
    return {
        "total": round(sum(breakdown.values()), 2),
        "breakdown": breakdown,
        "month_start": month_start,
    }
