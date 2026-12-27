<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/xiaomi/brand/dark_logo%402x.png">
  <img alt="Xiaomi Home for Home Assistant" src="custom_components/xiaomi/brand/logo%402x.png" height="96">
</picture>

# Xiaomi Home Websocket integration for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Lint](https://github.com/alex-savin/hassio-integration-xiaomi/actions/workflows/lint.yml/badge.svg)](https://github.com/alex-savin/hassio-integration-xiaomi/actions/workflows/lint.yml)

Home Assistant integration for the robot vacuums of a Xiaomi Home account, with a **live map**, cleaning of single rooms, and **dashboard cards**. It connects to the Xiaomi Home Websocket app, and receives the state of your vacuums as soon as the app has it.

## Prerequisites

- Home Assistant 2025.1 or newer
- The **[Xiaomi Home Websocket app](https://github.com/alex-savin/hassio-apps/tree/main/xiaomi-ws)**, version 1.2.0 or newer recommended. The dashboard cards need it for the map and for when a room was last cleaned. Apps were called add-ons before Home Assistant 2026.2, and need Home Assistant OS or a supervised installation.
- A Mi account with a robot vacuum that is set up in the Xiaomi Home app

The Home Assistant app logs in to the Xiaomi cloud and provides the state of your vacuums over a websocket. This integration connects to it and creates the entities.

> **Note:** This integration has the same domain, `xiaomi`, as the [Xiaomi router and camera integration](https://www.home-assistant.io/integrations/xiaomi/) of Home Assistant, and replaces it. You can't use both. The separate *Xiaomi Home*, *Xiaomi BLE* and *Xiaomi Gateway* integrations are not affected.

### Install the app

1. Add the app repository to Home Assistant:

   [![Add the repository to your Home Assistant instance.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Falex-savin%2Fhassio-apps)

   Or open the app store in the settings, click the three dots (⋮) → **Repositories**, and add `https://github.com/alex-savin/hassio-apps`.
2. Install **Xiaomi Home Websocket** and start it.

The app needs no configuration: your Mi account is entered in the integration. Its options, such as how often to fetch the state and the map, are described in the [app documentation](https://github.com/alex-savin/hassio-apps/tree/main/xiaomi-ws).

## Install the integration

### HACS (recommended)

HACS is called **Marketplace** since Home Assistant 2026.11.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=alex-savin&repository=hassio-integration-xiaomi&category=integration)

1. Click the button above. Or open HACS, click the three dots → **Custom repositories**, and add `https://github.com/alex-savin/hassio-integration-xiaomi` with the category **Integration**.
2. Download **Xiaomi Home Websocket**.
3. Restart Home Assistant.

### Manual

1. Download `xiaomi.zip` from the [latest release](https://github.com/alex-savin/hassio-integration-xiaomi/releases/latest), and extract it in the `custom_components` folder of your Home Assistant configuration directory. This creates the folder `custom_components/xiaomi`.
2. Restart Home Assistant.

## Configuration

Go to **Settings → Devices & services → Add integration**, and search for **Xiaomi Home Websocket**.

| Field | Description |
|-------|-------------|
| Websocket URL | Keep the default, `ws://a06ed963-xiaomi-ws:8080/ws`, if the app was installed from the repository above and runs on the same Home Assistant. For another host, see the port configuration in the app documentation |
| Mi account, password | The email address, phone number or Mi ID of your account, and its password |
| Region | The region that is set in the Xiaomi Home app: `cn`, `de`, `us`, `ru`, `sg`, `tw` or `i2` (India) |
| Device ID | How Xiaomi identifies this installation. Keep the generated ID; a new ID has to be verified again |
| API token | Only if `api_token` is set in the app |

If Xiaomi asks for a verification, it sends a code to your email address or phone, which you enter in the next step. The entities appear once the app has loaded your vacuums.

If Xiaomi later rejects the password or asks for a verification again, Home Assistant asks you to log in again.

To change the websocket URL or the API token, use **Reconfigure**. To change the account or the region, remove the integration and add it again.

## Entities (per vacuum)

| Type | Entities |
|------|----------|
| Vacuum | Start, stop, pause, return to the dock, locate, fan speed, and raw commands with `vacuum.send_command` |
| Camera | **Map**, with the names of the rooms. It is updated while the vacuum is cleaning |
| Sensors | Battery (%), Status, Cleaning Area (m²), Cleaning Time (minutes) |
| Binary sensors | Cleaning, Problem, Online |
| Selects | Fan Speed, Target Room |
| Buttons | Start, Stop, Pause, Return to Dock, Locate, Refresh (the state), Refresh Map, Clean Target Room |

**Fan speed:** Quiet, Balanced, Turbo, Max, and Gentle for mopping. Max Plus, which only some newer models have, is only listed while the vacuum uses it. Up to version 1.3.0, Gentle was wrongly called Max Plus.

**Target Room** only stores a room, and keeps it across restarts. **Clean Target Room** then cleans it. Both appear once the vacuum has reported its rooms, which it can't do while it is cleaning.

The entities are unavailable while the app can't be reached. If the state of a vacuum can't be read three times in a row, all of its entities except Online are unavailable too.

## Dashboard cards

<img alt="The map card while cleaning and the compact card in the light theme, the rooms card and the compact card in the dark theme" src="assets/cards.png" width="720">

The integration brings three cards, with nothing else to install. Edit a dashboard, add a card, search for "Xiaomi" in the list of cards, and choose your vacuum. If the cards aren't in the list after an update, reload the page.

| Card | Shows |
|------|-------|
| Xiaomi vacuum map (`custom:xiaomi-map-card`) | The floor plan. Tap rooms to choose them, set the suction and how often to go over each room, and start. While cleaning, it shows the path, the area, the time and the rooms that are done. If the vacuum is stuck, it says why and what to do |
| Xiaomi vacuum rooms (`custom:xiaomi-rooms-card`) | When each room was last cleaned, with a switch for each one. The rooms that are due are switched on already |
| Xiaomi vacuum compact (`custom:xiaomi-compact-card`) | One row with the state, and the buttons for right now |

- **When a room was last cleaned** is recorded by the app, starting with version 1.2.0. It counts a room once the vacuum has covered at least half of it, so it needs the map: `map_poll_interval_seconds` must not be `0` in the app. Until a room was cleaned once, the card says "Not recorded yet".
- **With an older app**, the map card shows the rooms as buttons instead of the floor plan.
- The cards are in English only.

All cards have these options:

| Option | Description |
|--------|-------------|
| `device_id` | The vacuum. Without it, the card shows the first one |
| `name` | A name to show instead of the device's. On the rooms card, it replaces the title "Rooms" |
| `due_days` | Rooms card only: after how many days a room is due. The default is 5 |

The theme variable `xiaomi-accent` changes the color of the buttons and the robot.

## Services

Besides the usual `vacuum.*` services (actions), there are:

| Service | Fields | Description |
|---------|--------|-------------|
| `xiaomi.clean_rooms` | `did`, `segments`, `repeat` (optional, 1 to 3) | Clean one or more rooms |
| `xiaomi.set_fan_speed` | `did`, `level` | Set the fan power as a number, such as 101 to 105 for Roborock |
| `xiaomi.send_command` | `did`, `method`, `params` (optional) | Send a raw command to the vacuum |
| `xiaomi.refresh_map` | `did` | Download the map now |
| `xiaomi.refresh_devices` | - | Fetch the list of vacuums again |

`did` is the Xiaomi device ID, and `segments` are the numbers of the rooms. Both are attributes of the vacuum entity: `did`, and `rooms` with the `segment_id` and `name` of each room. You can see them in **Tools → States** (**Developer Tools** before Home Assistant 2026.8).

The vacuum entity also has the attributes `current_room`, and `error` and `error_hint` while the vacuum has a problem. With app version 1.2.0, each room in `rooms` has the time it was `last_cleaned`.

## Events

| Event | Description |
|-------|-------------|
| `xiaomi_updated` | Fired on each update from the app, with its data in `payload` |
| `xiaomi_command_status` | Fired when a command has `started`, `finished` or failed (`error`), with `did`, `command`, `status`, `message` and `time` |

`finished` means that the vacuum has accepted the command, not that it is done cleaning.

## Automation examples

Replace `your_vacuum` with the name of your vacuum in the entity IDs, and `mobile_app_your_phone` with your own notification service.

### Clean rooms when everyone has left
```yaml
alias: Vacuum when everyone has left
triggers:
  - trigger: state
    entity_id: zone.home
    to: '0'
    for: '00:10:00'
conditions:
  - condition: state
    entity_id: vacuum.your_vacuum
    state: docked
  - condition: numeric_state
    entity_id: sensor.your_vacuum_battery
    above: 50
actions:
  - action: xiaomi.clean_rooms
    data:
      did: "{{ state_attr('vacuum.your_vacuum', 'did') }}"
      segments: [16, 17]  # segment IDs from the rooms attribute
```

### Send the map when cleaning is done
```yaml
alias: Vacuum is done
triggers:
  - trigger: state
    entity_id: vacuum.your_vacuum
    from: returning
    to: docked
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Vacuum is done
      message: >-
        Cleaned {{ states('sensor.your_vacuum_cleaning_area') }} m²
        in {{ states('sensor.your_vacuum_cleaning_time') }} minutes.
      data:
        image: /api/camera_proxy/camera.your_vacuum_map
```

### Notify if the vacuum has a problem
```yaml
alias: Vacuum problem
triggers:
  - trigger: state
    entity_id: binary_sensor.your_vacuum_problem
    from: 'off'
    to: 'on'
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Vacuum needs help
      message: >-
        {{ state_attr('vacuum.your_vacuum', 'error') or 'The vacuum reports a problem.' }}
        {{ state_attr('vacuum.your_vacuum', 'error_hint') or '' }}
```

## Troubleshooting

| Problem | What to check |
|---------|---------------|
| "Failed to connect to the Xiaomi Home add-on" | Is the app running, and is the websocket URL `ws://a06ed963-xiaomi-ws:8080/ws`? This also appears if the app can't reach Xiaomi; its log says so |
| "The add-on did not accept the API token" | The API token must be the same as `api_token` in the app |
| No entities | Does the region match the one in the Xiaomi Home app? |
| No Target Room | The vacuum must have a saved map with rooms. Wait until it is docked |
| "Configuration error" instead of a card | Reload the page. In the Home Assistant app for phones, close the app and open it again |
| No map | The vacuum uploads its map during or after cleaning. Press **Refresh Map** afterwards |

For more details, set `log_level` to `debug` in the app, and [open an issue](https://github.com/alex-savin/hassio-integration-xiaomi/issues) if that doesn't help.

## License

[MIT](LICENSE)
