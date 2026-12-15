"""Timemore Black Mirror Dot Bluetooth integration."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, replace
import logging

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.const import Platform
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .protocol import MODEL, NOTIFY, WRITE, Decoder, command

DOMAIN = "timemore_dot"
PLATFORMS = [Platform.SENSOR]
LOGGER = logging.getLogger(__name__)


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
            if values != (self.data or Readings()):
                self.async_set_updated_data(values)

        await client.start_notify(NOTIFY, notification)
        await client.write_gatt_char(WRITE, command(2, 6), response=False)
        await asyncio.sleep(0.15)
        await client.write_gatt_char(WRITE, command(2, 5), response=False)
        return True

    async def _run(self):
        while True:
            client = None
            try:
                device = bluetooth.async_ble_device_from_address(
                    self.hass, self.address, connectable=True
                )
                if device is not None:
                    client = await establish_connection(
                        BleakClientWithServiceCache, device, "Timemore Dot", max_attempts=2
                    )
                    if await self.subscribe(client):
                        while client.is_connected:
                            await asyncio.wait_for(self._sample.wait(), timeout=15)
                            self._sample.clear()
            except (BleakError, TimeoutError) as error:
                LOGGER.debug("Dot Bluetooth connection ended: %s", type(error).__name__)
            finally:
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
