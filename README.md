<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/xiaomi/brand/dark_logo%402x.png">
  <img alt="Xiaomi Home for Home Assistant" src="custom_components/xiaomi/brand/logo%402x.png" height="96">
</picture>

# Xiaomi Home Websocket (Home Assistant Integration)

A Home Assistant custom integration that surfaces your **Xiaomi Home robot
vacuums** as native HA entities — including a **live map camera** — by consuming
the websocket published by the companion
[Xiaomi Home Websocket add-on][addon].

```
[ Xiaomi Home Websocket add-on ]  ⇄  ws:// + HTTP  ⇄  [ this integration ]  ⇄  HA entities
        (holds the Mi session)                              (push-updated)
```

The add-on is the only component that talks to the Xiaomi cloud and holds your
account session. This integration pushes your credentials to the add-on once
(during setup, with 2FA assist), then listens on the websocket for state and
issues commands over HTTP. It uses **no polling** — entities are pushed via a
dispatcher signal as snapshots arrive (`iot_class: local_push`).

## Requirements

- The [Xiaomi Home Websocket add-on][addon] installed and running.
- The add-on's websocket URL, typically `ws://<add-on-hostname>:8080/ws`.

## Installation

### HACS (recommended)

1. HACS → Integrations → ⋮ → Custom repositories.
2. Add `https://github.com/alex-savin/hassio-integration-xiaomi` (category:
   Integration).
3. Install **Xiaomi Home Websocket**, then restart Home Assistant.

### Manual

Copy `custom_components/xiaomi/` into your HA `config/custom_components/` and
restart.

## Setup

Settings → Devices & Services → **Add Integration** → *Xiaomi Home Websocket*.

You'll be asked for:

| Field | Notes |
| --- | --- |
| Websocket URL | e.g. `ws://xiaomi-ws:8080/ws` (your add-on's hostname). |
| Mi account | Email, phone, or Mi ID. |
| Password | Your Mi account password. |
| Region | `cn`, `de`, `us`, `ru`, `sg`, `tw`, or `i2` — must match your account. |
| Device ID | Pre-filled with a stable random id; keep it so a verified 2FA trust sticks. |
| API token | Only if `api_token` is set in the add-on's options. |

If your account requires verification, a second step asks for the code sent to
your email/phone. This is a one-time step per device id.

If Xiaomi later rejects the login or asks for a verification again, Home Assistant
asks you to log in again. To change the URL or the API token, use **Reconfigure**
in the menu of the integration.

## Entities

One device per vacuum, with:

- **Vacuum** — start, stop, pause, return to dock, locate, fan-speed select,
  activity (cleaning/returning/docked/paused/idle/error), plus `send_command`
  for raw RPC. (Battery is exposed as a sensor, not on the vacuum entity.)
- **Camera** — the live vacuum **map** (rendered PNG with room labels), updated
  during cleans.
- **Sensors** — battery, status, cleaning area, cleaning time.
- **Binary sensors** — cleaning, problem, online.
- **Buttons** — start, stop, pause, return to dock, locate, refresh map,
  refresh, and **Clean Target Room** (cleans the room saved in the Target Room
  select).
- **Selects** — **Fan Speed** (Quiet, Balanced, Turbo, Max, and Gentle for
  mopping; Max Plus while a vacuum that has it uses it) and **Target Room** (pick a
  room from the vacuum's map to save as the default cleaning target). Selecting
  a room only **stores** the choice (persisted across restarts); it does not
  start a clean — press the **Clean Target Room** button, or run an automation
  reading the select, to actually clean it.

Entities are unavailable while the add-on can't be reached, or after several failed
attempts to read the vacuum's status.

## Services

| Service | Fields | Purpose |
| --- | --- | --- |
| `xiaomi.clean_rooms` | `did`, `segments` (list), `repeat?` | Clean specific rooms by segment id. |
| `xiaomi.set_fan_speed` | `did`, `level` | Set a raw miio fan power level. |
| `xiaomi.send_command` | `did`, `method`, `params?` | Send a raw miio/MIoT RPC (advanced). |
| `xiaomi.refresh_map` | `did` | Re-download and re-render the map now. |
| `xiaomi.refresh_devices` | — | Re-fetch the vacuum list from the cloud. |

`did` is the Xiaomi device id, shown in each vacuum's attributes and the device
page.

## Events

- `xiaomi_updated` — fired on every snapshot.
- `xiaomi_command_status` — fired on command start/finish/error.

## Notes

- Map updates are pulled by HA from the add-on's `map.png` endpoint; a
  `map_frame` websocket event nudges the camera to refresh during cleans.
- Querying the Xiaomi cloud too aggressively can trip rate limits; the add-on's
  poll and map intervals are configurable there.

[addon]: https://github.com/alex-savin/hassio-app-xiaomi-ws
