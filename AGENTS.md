# Timemore Dot contributor guide

This Home Assistant custom integration targets the TIMEMORE Black Mirror Dot
(`TES017`). Use the [vendor BLE specification](https://github.com/TIMEMORE-COFFEE/open-scale-protocol)
when changing protocol behavior.

## Bluetooth and setup

- Keep discovery limited to the Dot's manufacturer data and service UUID.
  Verify the model over GATT before subscribing to telemetry or sending scale
  commands.
- Pair only after a user confirms setup or reconfiguration. The BlueZ agent
  belongs to that pairing session and may confirm only the selected device.
  Never register it as the controller's default agent or clear other bonds.
- Keep normal reconnects independent of pairing. Preserve the existing config
  entry and entity IDs when re-pairing. A failed subscription or pairing
  attempt must release its resources so it can be retried.
- Keep fixtures synthetic. Omit real Bluetooth addresses, hostnames,
  credentials, and raw production captures from commits, issues, and PRs.

## Validation and releases

- For behavioral changes, reproduce the failure with a regression test before
  implementing the fix. Cover the negative cases at the relevant boundary.
- Use Python 3.14, install `requirements-test.txt`, and run
  `python -m pytest`. Keep HACS validation and hassfest enabled.
- For pairing or protocol changes, record what worked on a physical Dot.
  Check guided pairing, reconnecting after a normal wake, and real weight
  returning to zero after Tare. Report hardware checks that could not be run.
- Keep the manifest version and release tag aligned. Keep Marketplace
  compatibility and installation claims within what has been verified.
