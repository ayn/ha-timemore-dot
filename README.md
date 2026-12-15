# Timemore Dot for Home Assistant

Local Bluetooth integration for the TIMEMORE Black Mirror Dot, model **TES017**.
It exposes live weight in grams, flow rate in grams per second, elapsed timer
seconds, and battery percentage.

<!-- ha-marketplace:exclude-start -->

## Installation

In **Settings → Marketplace**, search for **Timemore Dot** and select **Install**.
If it does not appear in search yet, use the button below to add this repository
directly. The same button opens HACS on older Home Assistant versions.

[![Open in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ayn&repository=ha-timemore-dot&category=integration)

For a manual install, copy `custom_components/timemore_dot` into the Home
Assistant configuration's `custom_components` directory and restart.

<!-- ha-marketplace:exclude-end -->

## Pairing and use

For the first connection, hold the scale's underside button for about three
seconds until the LED flashes white rapidly. Keep it near the Home Assistant
Bluetooth adapter and close any phone or brewing app connected to the scale.
Accept the discovered **Timemore Dot** in **Settings → Devices & services**, or
add the integration manually while the scale is awake. Confirm pairing in
Home Assistant. The Dot's white LED turns solid once connected. For later uses,
wake it with a short press.

Keep the scale set to grams. The integration reads the unit from the device and
only displays weight and flow when it can verify grams. Readings become
unavailable when the Bluetooth stream disconnects or times out. The **Tare**
button zeros the scale while it is connected.

## Optional dashboard card

Paste this into a **Manual** card on an existing Home Assistant dashboard.
If you renamed the entities or added more than one Dot, use the entity IDs
listed on the scale's device page.

```yaml
type: entities
title: Timemore Dot
show_header_toggle: false
entities:
  - entity: sensor.timemore_dot_weight
    name: Weight
  - entity: sensor.timemore_dot_flow_rate
    name: Flow rate
  - entity: sensor.timemore_dot_timer
    name: Timer
  - entity: sensor.timemore_dot_battery
    name: Battery
  - type: button
    entity: button.timemore_dot_tare
    name: Tare
    action_name: Zero scale
    tap_action:
      action: perform-action
      perform_action: button.press
      target:
        entity_id: button.timemore_dot_tare
```

## Troubleshooting pairing on Linux

Pairing from Home Assistant requires a local BlueZ adapter. If the Dot loses its
bond, open its integration menu and choose **Reconfigure** to pair it again. A
host terminal with access to the same BlueZ controller can also help troubleshoot
pairing.

1. Temporarily disable the **Timemore Dot** integration if it is already
   configured, so it does not try to connect during pairing.
2. In `bluetoothctl`, run `info <Dot-address>`. If it already reports
   `Bonded: yes`, skip the pairing command.
3. Put the Dot in fast-flashing mode. Run `agent DisplayYesNo`,
   `default-agent`, and `pair <Dot-address>` in the same terminal. If prompted,
   confirm the request for the Dot.
4. Check that `info <Dot-address>` reports `Bonded: yes`, then run
   `agent off` and `quit`. Enable or add the integration in Home Assistant.

These steps apply to a local BlueZ adapter. Pairing through a Bluetooth proxy
has not been verified.

## Protocol and tests

The driver follows the [published TIMEMORE BLE specification](https://github.com/TIMEMORE-COFFEE/open-scale-protocol).
The [Decaid Dot driver](https://github.com/Sofronio/decaid-timemore-dot) documents
the zero checksums that some firmware sends on the notification path.
Other Timemore models have separate protocols and have not been tested here.

Use Python 3.14 to run the synthetic protocol and Home Assistant lifecycle tests.

```sh
python -m pip install -r requirements-test.txt
python -m pytest
```
