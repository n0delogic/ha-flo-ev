"""Constants for the FLO EV Charging integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "flo_ev"
MANUFACTURER: Final = "FLO"

CONF_REFRESH_TOKEN: Final = "refresh_token"

# How often the station state is polled, and how often the session history is refreshed.
SCAN_INTERVAL: Final = timedelta(seconds=60)
HISTORY_INTERVAL: Final = timedelta(minutes=10)
# Delay before refreshing after a start or stop command, so the cloud has time to reach the station.
COMMAND_REFRESH_DELAY: Final = 5

# Values used by the FLO mobile app (PingOne identity provider, Canadian region).
PINGONE_ENV: Final = "6cedc65f-98e2-4651-bdb8-88ee4936c9ba"
PINGONE_CLIENT_ID: Final = "f270e301-24ae-45fb-804d-98b9639f6183"
PINGONE_BASE: Final = f"https://auth.pingone.ca/{PINGONE_ENV}/as"
API_BASE: Final = "https://emobility.flo.ca"
SCOPE: Final = "eMobility:all"
