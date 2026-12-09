<p align="center">
  <img src="custom_components/flo_ev/brand/icon@2x.png" alt="FLO EV Charging" width="128">
</p>

<h1 align="center">FLO EV Charging for Home Assistant</h1>

<p align="center">
  Your <b>FLO Home</b> charging station in Home Assistant: live status, charging sessions, energy, cost,<br>
  and buttons to start or stop charging.
</p>

<p align="center">
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge" alt="HACS Custom"></a>
  <img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fn0delogic%2Fha-flo-ev%2Fmain%2Fcustom_components%2Fflo_ev%2Fmanifest.json&query=%24.version&label=version&style=for-the-badge&color=30d158" alt="Version">
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.2%2B-18BCF2.svg?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant 2025.2+">
  <a href="https://github.com/n0delogic/ha-flo-ev/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/n0delogic/ha-flo-ev/validate.yml?branch=main&style=for-the-badge&label=checks" alt="Checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/n0delogic/ha-flo-ev?style=for-the-badge" alt="License"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=n0delogic&repository=ha-flo-ev&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=flo_ev"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add the integration"></a>
</p>

<p align="center"><a href="README.fr.md">🇫🇷 Version française</a></p>

> [!IMPORTANT]
> **Unofficial project.** It is not affiliated with, endorsed by or supported by FLO. It talks to the same cloud API
> as the FLO mobile app, which FLO can change at any time. Use it at your own risk.

---

## ✨ Features

- 🔌 **Live status** of the station: available, vehicle plugged in, charging, paused, finished, faulted, offline
- ⚡ **Start and stop charging** from Home Assistant, a dashboard or an automation
- 📈 **Live charging data**: power, current, voltage and energy of the session in progress
- 🔒 **Restricted access** switch, the same setting as in the FLO app
- 📊 **Last session**: energy, cost, start, end and duration
- 🗓️ **Totals** for the last 31 days and the last 12 months, energy and cost, as computed by FLO
- 🔋 **Lifetime energy** sensor that grows during the session, ready for the **Energy dashboard**
- 💲 Costs use the **rate set in your FLO account** and the currency of your Home Assistant
- 🔐 Sign in once with your FLO email and password; Home Assistant asks again only if FLO stops accepting the session
- 🏠 One device per station, several stations per account
- 🛠️ A repair notice if your account also has an older station the app API cannot serve
- 🌍 English and French

## 🚀 Installation

### With HACS (recommended)

1. Click the **Open in HACS** button above, or in HACS open the menu (⋮) > **Custom repositories** and add
   `https://github.com/n0delogic/ha-flo-ev` with the type **Integration**.
2. Download **FLO EV Charging**, then restart Home Assistant.
3. Click **Add the integration** above, or go to **Settings > Devices & services > Add integration > FLO EV Charging**.
4. Sign in with the email and password you use in the FLO app.

### Manually

Copy `custom_components/flo_ev` into the `custom_components` folder of your configuration, restart Home Assistant,
then add the integration as above.

## 📟 Entities

| Entity | Type | Notes |
| --- | --- | --- |
| Status | Sensor | `available`, `plugged_in`, `charging`, `suspended_ev`, `suspended_evse`, `finished`, `faulted`, ... |
| Vehicle plugged in | Binary sensor | Plug |
| Charging | Binary sensor | Battery charging |
| Power, Current, Voltage | Sensors (kW, A, V) | Live, during a session |
| Session energy | Sensor (kWh) | Session in progress. Attributes: `session_state`, `start`, `open` |
| Online | Binary sensor | Connected to the FLO network (diagnostic) |
| Last session energy | Sensor (kWh) | Attributes: `start`, `end`, `duration_min`, `cost`, `rate` |
| Last session cost | Sensor | In your currency |
| Energy / cost, last 31 days | Sensors | As reported by FLO |
| Energy / cost, last 12 months | Sensors | As reported by FLO |
| Total energy delivered | Sensor (kWh) | `total_increasing`, for the Energy dashboard |
| Energy rate | Sensor | Diagnostic |
| Maximum current | Sensor (A) | Diagnostic |
| Start charging, Stop charging | Buttons | Stations that support remote start and stop |
| Restricted access | Switch | When on, a session only starts once approved (FLO app or the start button) |

The station state is refreshed every minute, every 30 seconds while a car is charging. History and totals are
refreshed every 10 minutes and right after a session ends or a button is pressed.

## 🤖 Automation ideas

**Tell me when charging is done**

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.flo_home_x6_charging   # your "Charging" entity
    from: "on"
    to: "off"
actions:
  - action: notify.mobile_app_my_phone
    data:
      message: >
        Charging finished: {{ states('sensor.flo_home_x6_last_session_energy') }} kWh,
        {{ states('sensor.flo_home_x6_last_session_cost') }} $.
```

**Start charging during off-peak hours** (if your car does not schedule it itself)

```yaml
triggers:
  - trigger: time
    at: "22:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.flo_home_x6_vehicle_plugged_in
    state: "on"
actions:
  - action: button.press
    target:
      entity_id: button.flo_home_x6_start_charging
```

**Energy dashboard:** add *Total energy delivered* under *Individual devices*.

## ✅ Supported stations

FLO Home stations shown in the FLO app under *My station* (X3, X5, X6, X8 on current firmware).

| Model | Status |
| --- | --- |
| FLO Home X6 | Tested (firmware 3.2.3) |
| FLO Home X3, X5, X8 | Should work, reports welcome |
| Public FLO stations | Not supported |

## 🔧 How it works

The FLO Home X6 only talks to the FLO cloud (OCPP) and has no local API. The integration signs in the same way as the
FLO app (PingOne, authorization code with PKCE) and reads the `v3.1/homestation` endpoints of the app API.
Your password and the renewal token stay in your Home Assistant configuration and are only sent to FLO's sign-in
service.

## 🩺 Troubleshooting

- **Diagnostics:** on the device page, *Download diagnostics*. Personal data (email, station ids, serial number) is removed.
- **Debug logs:** add this to `configuration.yaml`, restart, and attach the log to your issue:

  ```yaml
  logger:
    logs:
      custom_components.flo_ev: debug
  ```

- [Open an issue](https://github.com/n0delogic/ha-flo-ev/issues) with your station model and firmware.

## 🙏 Credits

The live session data, the restricted access switch, the history paging and several sign-in fixes come from
[jfchenier/ha-flo-ev](https://github.com/jfchenier/ha-flo-ev) by Jean-Francois Chenier, under the MIT license.

## 📄 License

[MIT](LICENSE)
