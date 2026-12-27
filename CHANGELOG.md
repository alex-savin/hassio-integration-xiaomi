# Changelog

All notable changes to this integration are documented here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.5.0] - 2026-12-26

### Added

- Three dashboard cards: a map to choose rooms on and to watch the vacuum clean,
  a list of the rooms by when they were last cleaned, and a compact row. They are
  in the list of cards after the update, with nothing else to install. The map
  and the times need version 1.2.0 of the app.
- The vacuum has the attributes `current_room`, and `error` and `error_hint` with
  what is wrong and what to do about it.

## [1.4.1] - 2026-12-26

### Fixed

- The setup suggested a websocket URL that does not exist. It now suggests the
  one of the add-on as installed from the `hassio-apps` repository. Existing
  setups are not changed.

### Changed

- The README describes how to install the add-on, and has examples of automations.

## [1.4.0] - 2026-12-26

### Added

- Icon and logos, shipped in `custom_components/xiaomi/brand/` (shown by Home
  Assistant 2026.3 and later).
- Home Assistant asks for a new login if Xiaomi rejects the stored one or wants a
  verification. Asking while the add-on is running needs an add-on version newer
  than 1.0.0.
- Reconfigure the URL of the add-on, and its optional API token.
- Tests.

### Changed

- **The fan speed 105 is now called Gentle, not Max Plus.** It is the speed for
  mopping, and the weakest one. Automations that set `Max Plus` to clean stronger
  should use `Max`. `Max Plus` is now 108, which only some newer models have.
- Entities are unavailable while the add-on can't be reached, instead of keeping
  their last state.

### Fixed

- Setup succeeded without any entities if Xiaomi asked for a verification.
- A failed status poll showed the vacuum as idle and cleared its sensors. The last
  state now stays until three polls in a row have failed.
- The list of rooms got lost when the add-on was restarted during a cleaning.
- Setup said "failed to connect" for a wrong password or code, and gave up before
  a slow login was done. A websocket URL without `/ws` did not work.
- Verification codes with special characters were sent wrong.
- The `clean_rooms` and other services accept a `did` written as a number.
- An unknown fan speed is an error, instead of being ignored.
- A lost connection is logged once, not on every attempt to reconnect.

## [1.3.0] - 2026-06-23

### Changed

- **Human-readable fan speed labels.** The Fan Speed select and the vacuum's
  fan-speed list now show **Quiet, Balanced, Turbo, Max, Max Plus** instead of
  the raw `quiet`/`max_plus` keys. Automations using the old lowercase strings
  should switch to the new labels.

### Removed

- **Fan Speed sensor** (`sensor.<vacuum>_fan_speed`). It only surfaced the raw
  numeric level and duplicated the Fan Speed select; the orphaned entity can be
  deleted from the entity registry after upgrading.
- **Deprecated vacuum battery.** Dropped the `battery_level` property and the
  `BATTERY` supported feature from the vacuum entity (deprecated in Home
  Assistant, removed in 2026.8). Battery level remains available via the
  existing `sensor.<vacuum>_battery` linked to the same device.

## [1.2.0] - 2026-06-23

### Changed

- **Room select no longer auto-cleans (behavior change).** The room dropdown
  (renamed **Clean Room → Target Room**) now *saves* the chosen room as the
  default cleaning target instead of starting a clean the moment you pick one.
  The selection is persistent state (restored across restarts), so it reflects
  the saved room rather than always showing "no selection". The entity id is
  unchanged (`select.<vacuum>_clean_room`); only the friendly name and behavior
  change. If you previously relied on selecting a room to start a clean, pair it
  with the new button below (or call `select.select_option` then the button /
  `xiaomi.clean_rooms` from an automation).

### Added

- **Clean Target Room button.** Cleans whichever room is saved in the Target
  Room select; raises a clear error if no room has been selected yet. Like the
  room select, it appears once the vacuum has reported its rooms.

## [1.1.0]

### Added

- **Fan Speed** and **Clean Room** select entities.

## [1.0.0]

### Added

- Initial release: Xiaomi Home robot vacuums as push-updated Home Assistant
  entities (vacuum, live map camera, sensors, binary sensors, buttons, selects)
  driven by the companion Xiaomi Home Websocket add-on.

[1.4.1]: https://github.com/alex-savin/hassio-integration-xiaomi/releases/tag/v1.4.1
[1.4.0]: https://github.com/alex-savin/hassio-integration-xiaomi/releases/tag/v1.4.0
[1.3.0]: https://github.com/alex-savin/hassio-integration-xiaomi/releases/tag/v1.3.0
[1.2.0]: https://github.com/alex-savin/hassio-integration-xiaomi/releases/tag/v1.2.0
[1.1.0]: https://github.com/alex-savin/hassio-integration-xiaomi/releases/tag/v1.1.0
[1.0.0]: https://github.com/alex-savin/hassio-integration-xiaomi/releases/tag/v1.0.0
