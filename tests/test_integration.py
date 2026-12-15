"""Exercise HA's actual config entry and entity lifecycle with fake GATT."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.timemore_dot.protocol import SERVICE, command

DOMAIN = "timemore_dot"
ADDRESS = "AA:BB:CC:DD:EE:01"


@pytest.mark.parametrize("advertisement", [b"\2\1", b"\1\1"])
async def test_connects_without_forcing_a_bond(hass, advertisement):
    from custom_components.timemore_dot import Scale

    scale = Scale(hass, ADDRESS)
    device = SimpleNamespace(address=ADDRESS)
    seen = SimpleNamespace(manufacturer_data={65535: advertisement}, service_uuids=[SERVICE])
    with (
        patch("homeassistant.components.bluetooth.async_ble_device_from_address", return_value=device),
        patch("homeassistant.components.bluetooth.async_last_service_info", return_value=seen),
        patch("custom_components.timemore_dot.establish_connection", side_effect=asyncio.CancelledError) as connect,
        pytest.raises(asyncio.CancelledError),
    ):
        await scale._run()
    assert not connect.call_args.kwargs.get("pair", False)


@pytest.mark.parametrize("accepted", [True, False])
async def test_tare_button_waits_for_scale_reply(hass, enable_custom_integrations, accepted):
    entry = MockConfigEntry(
        domain=DOMAIN, title="Timemore Dot", data={"address": ADDRESS}, unique_id=ADDRESS
    )
    entry.add_to_hass(hass)
    with patch("custom_components.timemore_dot.Scale.start"):
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    button = er.async_get(hass).async_get_entity_id("button", DOMAIN, f"{ADDRESS}_tare")
    assert button is not None
    assert hass.states.get(button).state == STATE_UNAVAILABLE

    client = AsyncMock()
    client.read_gatt_char.return_value = b"TES017"
    client.is_connected = True
    await entry.runtime_data.subscribe(client)
    callback = client.start_notify.call_args.args[1]

    async def echo_tare(uuid, packet, *, response):
        assert uuid.startswith("0000fff2-")
        assert packet == command(3, 13)
        assert response is False
        callback(None, command(3, 13, bytes([accepted])))

    client.write_gatt_char.side_effect = echo_tare
    callback(None, command(1, 1, bytes(9)))
    if accepted:
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    else:
        with pytest.raises(HomeAssistantError, match="rejected"):
            await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert client.write_gatt_char.await_count == 3

    client.is_connected = False
    with pytest.raises(HomeAssistantError, match="disconnected"):
        await entry.runtime_data.async_tare()
    assert client.write_gatt_char.await_count == 3
    assert await hass.config_entries.async_unload(entry.entry_id)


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


async def test_stalled_subscription_disconnects_before_retry(hass):
    from custom_components.timemore_dot import Scale

    scale = Scale(hass, ADDRESS)
    client = AsyncMock()
    client.read_gatt_char.return_value = b"TES017"
    disconnected = asyncio.Event()

    async def stalled_notification(*args):
        await asyncio.Event().wait()

    client.start_notify.side_effect = stalled_notification
    client.disconnect.side_effect = disconnected.set
    with (
        patch("homeassistant.components.bluetooth.async_ble_device_from_address", return_value=object()),
        patch("custom_components.timemore_dot.establish_connection", return_value=client),
        patch("custom_components.timemore_dot.GATT_SETUP_TIMEOUT", 0.01),
    ):
        task = asyncio.create_task(scale._run())
        try:
            await asyncio.wait_for(disconnected.wait(), timeout=1)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    client.disconnect.assert_awaited_once()


async def test_manual_flow_without_visible_scale(hass, enable_custom_integrations):
    with patch("homeassistant.components.bluetooth.async_discovered_service_info", return_value=[]):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_manual_flow_pairs_after_user_confirms_and_retries(
    hass, enable_custom_integrations
):
    info = SimpleNamespace(
        address=ADDRESS, connectable=True, manufacturer_data={65535: b"\2\1"},
        service_uuids=[SERVICE],
    )
    device = SimpleNamespace(address=ADDRESS)
    with (
        patch("homeassistant.components.bluetooth.async_discovered_service_info", return_value=[info]),
        patch("homeassistant.components.bluetooth.async_last_service_info", return_value=info),
        patch("homeassistant.components.bluetooth.async_ble_device_from_address", return_value=device),
        patch("custom_components.timemore_dot.Scale.start"),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"address": ADDRESS}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "confirm"
        with patch("custom_components.timemore_dot.config_flow.async_pair_dot",
                   side_effect=["cannot_pair", None]) as pair:
            failed = await hass.config_entries.flow.async_configure(result["flow_id"], {})
            assert failed["errors"] == {"base": "cannot_pair"}
            result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert pair.await_count == 2
        assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reconfigure_pauses_the_existing_connection_worker(hass, enable_custom_integrations):
    entry = MockConfigEntry(
        domain=DOMAIN, title="Timemore Dot", data={"address": ADDRESS}, unique_id=ADDRESS
    )
    entry.add_to_hass(hass)
    with patch("custom_components.timemore_dot.Scale.start"):
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    scale = entry.runtime_data
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
    )
    assert flow["step_id"] == "reconfigure"

    async def fail_pairing(address):
        assert address == ADDRESS
        stop.assert_awaited_once()
        start.assert_not_called()
        return "cannot_pair"

    with (
        patch.object(scale, "stop", new_callable=AsyncMock) as stop,
        patch.object(scale, "start") as start,
        patch("custom_components.timemore_dot.config_flow.DotConfigFlow._async_pair", side_effect=fail_pairing),
    ):
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["errors"] == {"base": "cannot_pair"}
    start.assert_called_once_with(entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
