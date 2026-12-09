# FLO EV Charging for Home Assistant

[Version française](README.fr.md)

Brings your **FLO Home** charging station into Home Assistant: live status, charging sessions, energy and cost,
plus buttons to start and stop charging.

> **Unofficial.** This project is not affiliated with, endorsed by or supported by FLO. It uses the same cloud
> API as the FLO mobile app, which FLO may change at any time. Use it at your own risk.

## What you get

One device per FLO Home station on your account, with:

| Entity | Details |
| --- | --- |
| Status | Available, plugged in, charging, paused (vehicle or station), finished, faulted, offline... |
| Vehicle plugged in, Charging | Binary sensors, handy for automations |
| Online | Whether the station is connected to the FLO network |
| Last session energy and cost | With start, end and duration as attributes |
| Energy and cost, last 31 days and last 12 months | As reported by FLO |
| Total energy delivered | Grows with every completed session; use it in the **Energy dashboard** |
| Energy rate, maximum current | Diagnostic |
| Start charging, Stop charging | Buttons (stations that support remote start and stop) |

Costs use the rate set in your FLO account and the currency of your Home Assistant installation.

The station state is read every minute; history and totals every 10 minutes and right after a session ends.

## Supported stations

FLO Home stations managed in the FLO app under *My station* (X3, X5, X6, X8 on current firmware).
Tested on a **FLO Home X6** (firmware 3.2.3). Reports for other models are welcome.

Public FLO stations are not supported.

## Installation

### HACS (recommended)

1. In HACS, open the menu (three dots) and choose **Custom repositories**.
2. Add `https://github.com/n0delogic/ha-flo-ev` with the category **Integration**.
3. Install **FLO EV Charging**, then restart Home Assistant.

### Manual

Copy `custom_components/flo_ev` into the `custom_components` folder of your configuration, then restart.

## Setup

**Settings > Devices & services > Add integration > FLO EV Charging**, then sign in with the email and password
of the FLO app. If FLO later stops accepting the saved sign-in, Home Assistant asks for the password again.

## How it works

The FLO Home X6 only talks to the FLO cloud (OCPP), so there is no local API. The integration signs in like the
app (PingOne, authorization code with PKCE) and reads the `v3.1/homestation` endpoints of the app API. Your
password and the renewal token stay in your Home Assistant configuration; they are only sent to FLO's sign-in
service.

## Troubleshooting

* Download the diagnostics from the device page (personal data is removed) and attach them to an issue.
* Debug logs: add `custom_components.flo_ev: debug` under `logger:` in `configuration.yaml`.

## License

MIT
