# Timemore Dot for Home Assistant

Local Bluetooth integration for the TIMEMORE Black Mirror Dot, model **TES017**.
It exposes live weight in grams, flow rate in grams per second, elapsed timer
seconds, and battery percentage.

[![Open in HACS or Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ayn&repository=ha-timemore-dot&category=integration)

## Installation

Add this repository as a custom integration in Home Assistant Marketplace or
HACS, install **Timemore Dot**, and restart Home Assistant. For a manual install,
copy `custom_components/timemore_dot` into the Home Assistant configuration's
`custom_components` directory and restart.

For the first connection, hold the scale's underside button for about three
seconds until the LED flashes white rapidly. Keep it near the Home Assistant
Bluetooth adapter and close any phone or brewing app connected to the scale.
Accept the discovered **Timemore Dot** in **Settings → Devices & services**, or
add the integration manually while the scale is awake. If the Dot briefly goes
solid and starts flashing again, see the BlueZ pairing steps below.

Keep the scale set to grams. The integration reads the unit from the device and
only displays weight and flow when it can verify grams. Readings become
unavailable when the Bluetooth stream disconnects or times out. The **Tare**
button zeros the scale while it is connected.

### First-time pairing on Linux

A Linux host using BlueZ may discover the Dot but drop the connection during
notification setup. If the host log says `No agent available` or
`device_confirm_passkey: Operation not permitted`, bond the scale once on the
Home Assistant host. Use a host terminal with access to the same BlueZ
controller as Home Assistant.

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
