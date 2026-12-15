"""Konstanten für die diginamic-Wasserzähler-Integration."""

DOMAIN = "diginamic_wasser"

CONF_METER_NUMBER = "meter_number"
CONF_TENANT = "tenant"
CONF_SCAN_INTERVAL_HOURS = "scan_interval_hours"

DEFAULT_TENANT = "rietheim-weilheim"
DEFAULT_SCAN_INTERVAL_HOURS = 6

# Basis-URL des diginamic-Bürgerportals (Netze BW). Der Mandant (Gemeinde)
# steht in der Portal-Adresse: .../frontend/<mandant>/login
API_BASE = "https://metering.diginamic.de/backend"
