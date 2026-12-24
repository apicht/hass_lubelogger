"""Constants for the LubeLogger integration."""

from datetime import timedelta
from typing import Final

# Integration identifiers
DOMAIN: Final = "lubelogger"
MANUFACTURER: Final = "LubeLogger"

# Configuration keys (using Home Assistant's standard CONF_* where possible)
CONF_URL: Final = "url"

# Default values
DEFAULT_SCAN_INTERVAL: Final = timedelta(minutes=30)

# API endpoints
API_VEHICLES: Final = "/api/vehicles"
API_VEHICLE_INFO: Final = "/api/vehicle/info"
API_ADD_ODOMETER: Final = "/api/vehicle/odometerrecords/add"
API_ADD_GAS: Final = "/api/vehicle/gasrecords/add"
API_ADD_REMINDER: Final = "/api/vehicle/reminders/add"
API_GET_GAS: Final = "/api/vehicle/gasrecords"

# Monthly spend category -> endpoint. Gas is fetched in full separately.
API_COST_RECORDS: Final = {
    "service": "/api/vehicle/servicerecords",
    "repair": "/api/vehicle/repairrecords",
    "upgrade": "/api/vehicle/upgraderecords",
    "tax": "/api/vehicle/taxrecords",
}

# Sensor keys
SENSOR_SERVICE_COST: Final = "service_record_cost"
SENSOR_REPAIR_COST: Final = "repair_record_cost"
SENSOR_UPGRADE_COST: Final = "upgrade_record_cost"
SENSOR_TAX_COST: Final = "tax_record_cost"
SENSOR_GAS_COST: Final = "gas_record_cost"
SENSOR_ODOMETER: Final = "last_reported_odometer"
SENSOR_NEXT_REMINDER: Final = "next_reminder"
SENSOR_FUEL_ECONOMY: Final = "fuel_economy"
SENSOR_AVERAGE_FUEL_ECONOMY: Final = "average_fuel_economy"
SENSOR_MONTHLY_SPEND: Final = "monthly_spend"
SENSOR_LAST_MONTH_SPEND: Final = "last_month_spend"

# Unit type markers for dynamic unit resolution
UNIT_TYPE_CURRENCY: Final = "currency"
UNIT_TYPE_DISTANCE: Final = "distance"
UNIT_TYPE_FUEL_ECONOMY: Final = "fuel_economy"

# Options flow
CONF_DISTANCE_UNIT: Final = "distance_unit"
# Records whether the distance unit was chosen by the user or guessed from
# Home Assistant's unit system. A guess gets a repairs issue asking for
# confirmation, since LubeLogger's API cannot report its own unit.
CONF_DISTANCE_UNIT_CONFIRMED: Final = "distance_unit_confirmed"
DISTANCE_UNIT_MILES: Final = "miles"
DISTANCE_UNIT_KILOMETERS: Final = "kilometers"
CONF_FUEL_ECONOMY_UNIT: Final = "fuel_economy_unit"
FUEL_ECONOMY_MPG_UK: Final = "mpg_uk"
FUEL_ECONOMY_MPG_US: Final = "mpg_us"
FUEL_ECONOMY_L_100KM: Final = "l_100km"

# Repairs
ISSUE_DISTANCE_UNIT_UNCONFIRMED: Final = "distance_unit_unconfirmed"

# Service names
SERVICE_ADD_ODOMETER: Final = "add_odometer_record"
SERVICE_ADD_GAS: Final = "add_gas_record"
SERVICE_ADD_REMINDER: Final = "add_reminder"

# Attribute keys for next_reminder sensor
ATTR_REMINDER_ID: Final = "reminder_id"
ATTR_URGENCY: Final = "urgency"
ATTR_METRIC: Final = "metric"
ATTR_DUE_DATE: Final = "due_date"
ATTR_DUE_ODOMETER: Final = "due_odometer"
ATTR_DUE_DAYS: Final = "due_days"
ATTR_DUE_DISTANCE: Final = "due_distance"
ATTR_TAGS: Final = "tags"

# Attribute keys for gas_record_cost sensor
ATTR_LAST_ODOMETER: Final = "last_odometer"
ATTR_LAST_DATE: Final = "last_date"
ATTR_LAST_FUEL_CONSUMED: Final = "last_fuel_consumed"
ATTR_LAST_COST: Final = "last_cost"
