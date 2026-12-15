"""Exercise HA's actual config entry and entity lifecycle with fake GATT."""
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.timemore_dot.protocol import command

DOMAIN = "timemore_dot"
ADDRESS = "AA:BB:CC:DD:EE:01"


async def test_config_entry_updates_sensors_and_unloads(hass, enable_custom_integrations):
    entry = MockConfigEntry(
        domain=DOMAIN, title="Timemore Dot", data={"address": ADDRESS}, unique_id=ADDRESS
    )
    entry.add_to_hass(hass)
    with patch("custom_components.timemore_dot.Scale.start"):
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    scale = entry.runtime_data
    registry = er.async_get(hass)
    weight = registry.async_get_entity_id("sensor", DOMAIN, f"{ADDRESS}_weight")
    battery = registry.async_get_entity_id("sensor", DOMAIN, f"{ADDRESS}_battery")
    assert hass.states.get(weight).state == STATE_UNAVAILABLE

    import struct

    client = AsyncMock()
    client.read_gatt_char.return_value = bytearray(b"TES017")
    await scale.subscribe(client)
    callback = client.start_notify.call_args.args[1]
    callback(None, command(2, 6, b"\0"))
    callback(None, command(1, 1, struct.pack(">ihHB", 332, 6, 12, 0)))
    callback(None, command(2, 5, b"\2\x47"))
    assert hass.states.get(weight).state == "33.2"
    assert hass.states.get(battery).state == "71"
    callback(None, command(1, 1, struct.pack(">ihHB", 0, 0, 12, 1)))
    assert hass.states.get(weight).state == STATE_UNAVAILABLE

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert hass.states.get(weight).state == STATE_UNAVAILABLE


async def test_wrong_device_does_not_subscribe(hass, enable_custom_integrations):
    from custom_components.timemore_dot import Scale

    client = AsyncMock()
    client.read_gatt_char.return_value = b"TES018"
    scale = Scale(hass, ADDRESS)
    assert not await scale.subscribe(client)
    client.start_notify.assert_not_called()
    client.write_gatt_char.assert_not_called()


async def test_manual_flow_without_visible_scale(hass, enable_custom_integrations):
    with patch("homeassistant.components.bluetooth.async_discovered_service_info", return_value=[]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"
