"""Anonymized API responses, shaped like real FLO Home X6 answers (late 2026)."""

from __future__ import annotations

import copy

STATION_UID = "00000000-0000-4000-8000-000000000001"

HOME_STATIONS = {
    "ocpiHomeStations": [
        {
            "chargingStationUid": STATION_UID,
            "chargingStationId": "00000000-0000-4000-8000-000000000002",
            "physicalReference": "TEST001",
            "connectionStatus": "Online",
            "evse": {
                "id": "1",
                "status": "Available",
                "capabilities": ["RemoteStartStop"],
                "connectors": [{"type": "IEC_62196_T1", "maxAmperage": 48}],
                "lastUpdated": "2026-11-22T15:00:00+00:00",
            },
            "model": "FLO Home X6",
            "modelType": "X6",
            "firmwareVersion": "3.2.3",
            "schedule": {"kind": "manual", "isEnabled": True, "seasons": []},
            "demandResponse": {"upcoming": []},
            "stationPreferences": {
                "nickname": "Garage",
                "configurations": {
                    "restrictedAccess": {"value": False, "version": "1.0.0"},
                    "timezone": {"value": "America/Toronto", "version": "1.0.0"},
                },
            },
        }
    ],
    "legacyHomeStations": [],
}

HISTORY = {
    "summary": {
        "last12Months": {"energyCost": 600.5, "energyTransferredWh": 5500000.0},
        "last31Days": {"energyCost": 50.25, "energyTransferredWh": 450000.0},
    },
    "sessions": [
        {
            "uid": "session-a",
            "startDate": "2026-11-20T18:00:00.000-05:00",
            "endDate": "2026-11-21T06:30:00.000-05:00",
            "energyTransferredWh": 41234.5,
            "energyCost": 4.54,
            "energyRate": 0.11,
        },
        {
            "uid": "session-b",
            "startDate": "2026-11-17T19:00:00.000-05:00",
            "endDate": "2026-11-18T05:00:00.000-05:00",
            "energyTransferredWh": 38765.4,
            "energyCost": 4.26,
            "energyRate": 0.11,
        },
        {"uid": "in-progress", "startDate": "2026-11-22T19:00:00-05:00", "endDate": None, "energyTransferredWh": 1000},
    ],
    "nextLink": None,
}

ENERGY_RATE = {"chargingStationUid": STATION_UID, "activeTariffType": "Regional", "regionalTariff": {"rate": 0.078}}


def stations(status: str = "Available", online: bool = True) -> dict:
    data = copy.deepcopy(HOME_STATIONS)
    data["ocpiHomeStations"][0]["evse"]["status"] = status
    data["ocpiHomeStations"][0]["connectionStatus"] = "Online" if online else "Offline"
    return data


def live(
    state: str = "Charging", wh: float = 10000.0, start: str = "2026-11-22T19:00:00-05:00", sid: str = "live-1"
) -> dict:
    """An entry of v3.1/user/sessions (its id differs from the history uid of the same session)."""
    return {
        "id": sid,
        "sessionState": state,
        "amperage": 32.0,
        "voltage": 240.0,
        "energyTransferredWh": wh,
        "startDate": start,
        "station": {"id": STATION_UID},
    }
