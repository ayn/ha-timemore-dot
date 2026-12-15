"""Timemore Black Mirror Dot Bluetooth integration."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, replace
import logging

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .protocol import MODEL, NOTIFY, TARE, WRITE, Decoder, command

DOMAIN = "timemore_dot"
PLATFORMS = [Platform.SENSOR, Platform.BUTTON]
LOGGER = logging.getLogger(__name__)
GATT_SETUP_TIMEOUT = 10
NOTIFY_START_GRACE = 0.5


@dataclass(frozen=True)
class Readings:
    weight: float | None = None
    flow: float | None = None
    timer: int | None = None
    battery: int | None = None
    unit: int | None = None


class Scale(DataUpdateCoordinator[Readings | None]):
    """Own one connection and publish only changed readings."""

    def __init__(self, hass, address, entry=None):
        super().__init__(hass, LOGGER, name=DOMAIN, config_entry=entry)
        self.address = address
        self._task = None
        self._sample = asyncio.Event()
        self._client = None
        self._tare_lock = asyncio.Lock()
        self._tare_reply: asyncio.Future[bool | None] | None = None
        self.device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            manufacturer="Timemore",
            name="Timemore Dot",
            model="Black Mirror Dot (TES017)",
        )

    @property
    def connected(self):
        return self._client is not None and self._client.is_connected

    async def async_tare(self):
        async with self._tare_lock:
            client = self._client
            if client is None or not client.is_connected:
                raise HomeAssistantError("The Timemore Dot is disconnected.")
            self._tare_reply = self.hass.loop.create_future()
            try:
                async with asyncio.timeout(3):
                    await client.write_gatt_char(WRITE, command(3, TARE), response=False)
                    accepted = await self._tare_reply
            except TimeoutError as error:
                raise HomeAssistantError("The Timemore Dot did not confirm tare.") from error
            except BleakError as error:
                raise HomeAssistantError("Could not send tare to the Timemore Dot.") from error
            finally:
                self._tare_reply = None
            if accepted is None:
                raise HomeAssistantError("The Timemore Dot disconnected during tare.")
            if not accepted:
                raise HomeAssistantError("The Timemore Dot rejected tare.")

    def start(self, entry):
        self._task = entry.async_create_background_task(
            self.hass, self._run(), f"{DOMAIN} Bluetooth connection"
        )

    async def stop(self):
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def subscribe(self, client):
        model = await client.read_gatt_char(MODEL)
        if model.rstrip(b"\0").strip() != b"TES017":
            LOGGER.debug("Connected Bluetooth device did not report model TES017")
            return False
        decoder = Decoder()
        self._sample.clear()

        def notification(_sender, data):
            values = self.data or Readings()
            for code, sample in decoder.feed(data):
                if code == 1:
                    weight, flow, timer = sample
                    values = replace(values, weight=weight, flow=flow, timer=timer)
                    self._sample.set()
                elif code == 5:
                    values = replace(values, battery=sample)
                elif code == 6:
                    values = replace(values, unit=sample)
                elif code == TARE and self._tare_reply and not self._tare_reply.done():
                    self._tare_reply.set_result(sample)
            if values != (self.data or Readings()):
                self.async_set_updated_data(values)

        self._client = client
        subscription = asyncio.create_task(client.start_notify(NOTIFY, notification))
        try:
            # BlueZ may keep StartNotify pending while the scale is ready to
            # receive its initial queries. Start listening before sending them.
            await asyncio.wait({subscription}, timeout=NOTIFY_START_GRACE)
            if subscription.done():
                subscription.result()
            await client.write_gatt_char(WRITE, command(2, 6), response=False)
            await asyncio.sleep(0.15)
            await client.write_gatt_char(WRITE, command(2, 5), response=False)
            await subscription
        finally:
            if not subscription.done():
                subscription.cancel()
            await asyncio.gather(subscription, return_exceptions=True)
        return True

    async def _run(self):
        while True:
            client = None
            try:
                device = bluetooth.async_ble_device_from_address(
                    self.hass, self.address, connectable=True
                )
                if device is not None:
                    # General advertising lets a new central connect over GATT.
                    # Forcing OS-level bonding can fail even when GATT works.
                    LOGGER.debug("Connecting to the Dot over GATT")
                    client = await establish_connection(
                        BleakClientWithServiceCache, device, "Timemore Dot", max_attempts=2
                    )
                    try:
                        async with asyncio.timeout(GATT_SETUP_TIMEOUT):
                            subscribed = await self.subscribe(client)
                    except TimeoutError as error:
                        raise TimeoutError("reading the Dot model or subscribing to telemetry") from error
                    if subscribed:
                        while client.is_connected:
                            await asyncio.wait_for(self._sample.wait(), timeout=15)
                            self._sample.clear()
            except (BleakError, TimeoutError) as error:
                LOGGER.debug("Dot Bluetooth connection ended: %s: %s", type(error).__name__, error)
            finally:
                self._client = None
                if self._tare_reply and not self._tare_reply.done():
                    self._tare_reply.set_result(None)
                if self.data is not None:
                    self.async_set_updated_data(None)
                if client is not None:
                    with suppress(BleakError, TimeoutError):
                        await asyncio.wait_for(client.disconnect(), timeout=10)
            await asyncio.sleep(15)


async def async_setup_entry(hass, entry):
    scale = Scale(hass, entry.data["address"], entry)
    entry.runtime_data = scale
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    scale.start(entry)
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.stop()
    return True
