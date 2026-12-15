"""Pair a selected Dot with Home Assistant's local BlueZ controller."""

import asyncio
from contextlib import suppress
import logging
import re

from dbus_fast import BusType, Message, MessageType
from dbus_fast.aio import MessageBus
from dbus_fast.errors import DBusError
from dbus_fast.service import ServiceInterface, method

LOGGER = logging.getLogger(__name__)
BLUEZ = "org.bluez"
DEVICE = f"{BLUEZ}.Device1"
AGENT = "/org/timemore_dot/agent"


class DotAgent(ServiceInterface):
    """Confirm only the Dot selected in this pairing flow."""

    def __init__(self, device_path):
        super().__init__(f"{BLUEZ}.Agent1")
        self.device_path = device_path

    def _verify_device(self, device):
        if device != self.device_path:
            raise DBusError(f"{BLUEZ}.Error.Rejected", "Only the selected Timemore Dot is authorized")

    @method()
    def RequestConfirmation(self, device: "o", passkey: "u"):
        self._verify_device(device)

    @method()
    def RequestAuthorization(self, device: "o"):
        self._verify_device(device)

    @method()
    def DisplayPasskey(self, device: "o", passkey: "u", entered: "q"):
        self._verify_device(device)

    @method()
    def Release(self):
        """Allow BlueZ to release this session's agent."""

    @method()
    def Cancel(self):
        """Allow BlueZ to cancel this session's confirmation."""


async def _call(bus, path, interface, method_name, signature="", body=None):
    reply = await bus.call(Message(
        destination=BLUEZ, path=path, interface=interface, member=method_name,
        signature=signature, body=body or [],
    ))
    if reply is None:
        raise DBusError(f"{BLUEZ}.Error.Failed", "BlueZ did not reply")
    if reply.message_type == MessageType.ERROR:
        raise DBusError(reply.error_name, str(reply.body[0]) if reply.body else "")
    return reply.body


async def async_pair_dot(device, *, pairing_mode: bool) -> str | None:
    """Return a config flow error, or None after establishing a local bond."""
    path = device.details.get("path") if isinstance(device.details, dict) else None
    suffix = "dev_" + device.address.upper().replace(":", "_")
    if not isinstance(path, str) or not re.fullmatch(r"/org/bluez/hci\d+/" + re.escape(suffix), path):
        return "unsupported_adapter"

    bus = None
    pairing = False
    try:
        async with asyncio.timeout(40):
            bus = MessageBus(bus_type=BusType.SYSTEM)
            await bus.connect()
            properties = (await _call(
                bus, path, "org.freedesktop.DBus.Properties", "GetAll", "s", [DEVICE]
            ))[0]
            paired = properties.get("Bonded") or properties.get("Paired")
            if paired and paired.value:
                return None
            if not pairing_mode:
                return "pairing_mode_required"
            bus.export(AGENT, DotAgent(path))
            await _call(bus, "/org/bluez", f"{BLUEZ}.AgentManager1", "RegisterAgent", "os",
                        [AGENT, "DisplayYesNo"])
            pairing = True
            await _call(bus, path, DEVICE, "Pair")
            pairing = False
    except (DBusError, OSError, EOFError, TimeoutError) as error:
        LOGGER.debug("Could not pair the selected Dot over BlueZ: %s", error)
        return "cannot_pair"
    finally:
        if bus is not None:
            try:
                if pairing:
                    with suppress(DBusError, OSError, EOFError, TimeoutError):
                        async with asyncio.timeout(2):
                            await _call(bus, path, DEVICE, "CancelPairing")
            finally:
                # BlueZ unregisters application agents when their bus closes.
                bus.disconnect()
    return None
