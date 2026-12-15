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
seconds until the LED flashes white rapidly. Keep it near a Home Assistant
Bluetooth adapter or proxy that supports active connections. Close any phone or brewing app
connected to the scale. Accept the discovered **Timemore Dot** in **Settings →
Devices & services**, or add the integration manually while the scale is awake.

Keep the scale set to grams. The integration reads the unit from the device and
only displays weight and flow when it can verify grams. Readings become
unavailable when the Bluetooth stream disconnects or times out. The integration
reconnects when the scale is in range and available. The **Tare** button zeros the scale while it is connected.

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
