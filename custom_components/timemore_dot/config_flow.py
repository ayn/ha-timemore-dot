"""Discover and configure a Timemore Black Mirror Dot."""

import voluptuous as vol
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigFlow

from . import DOMAIN
from .pairing import async_pair_dot
from .protocol import is_dot


class DotConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_bluetooth(self, discovery_info):
        if not discovery_info.connectable or not is_dot(
            discovery_info.manufacturer_data, discovery_info.service_uuids
        ):
            return self.async_abort(reason="unsupported_device")
        await self.async_set_unique_id(discovery_info.address.upper())
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": "Timemore Dot"}
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        errors = {}
        if user_input is not None:
            address = self.unique_id
            if error := await self._async_pair(address):
                errors["base"] = error
            else:
                return self.async_create_entry(title="Timemore Dot", data={"address": address})
        self._set_confirm_only()
        return self.async_show_form(step_id="confirm", errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            scale = getattr(entry, "runtime_data", None)
            if scale is not None:
                await scale.stop()
            try:
                error = await self._async_pair(entry.data["address"])
            finally:
                if scale is not None:
                    scale.start(entry)
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(entry)
        return self.async_show_form(step_id="reconfigure", errors=errors)

    async def _async_pair(self, address):
        info = bluetooth.async_last_service_info(self.hass, address, connectable=True)
        device = bluetooth.async_ble_device_from_address(self.hass, address, connectable=True)
        if device is None or info is None or not is_dot(info.manufacturer_data, info.service_uuids):
            return "device_unavailable"
        pairing_mode = info.manufacturer_data[65535][:2] == b"\x02\x01"
        return await async_pair_dot(device, pairing_mode=pairing_mode)

    async def async_step_user(self, user_input=None):
        configured = self._async_current_ids()
        devices = {
            info.address.upper(): f"Timemore Dot ({info.address[-5:]})"
            for info in bluetooth.async_discovered_service_info(self.hass, connectable=True)
            if info.address.upper() not in configured
            and is_dot(info.manufacturer_data, info.service_uuids)
        }
        if not devices:
            return self.async_abort(reason="no_devices_found")
        if user_input is not None and user_input.get("address") in devices:
            address = user_input["address"]
            await self.async_set_unique_id(address)
            self._abort_if_unique_id_configured()
            return await self.async_step_confirm()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("address"): vol.In(devices)}),
        )
