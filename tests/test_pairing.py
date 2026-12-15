"""Check local BlueZ pairing scope and cleanup."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from dbus_fast import MessageType, Variant
from dbus_fast.errors import DBusError
import pytest

from custom_components.timemore_dot.pairing import AGENT, DotAgent, async_pair_dot

ADDRESS = "AA:BB:CC:DD:EE:01"
PATH = "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_01"
DEVICE = SimpleNamespace(address=ADDRESS, details={"path": PATH})


def test_pairing_agent_rejects_confirmation_for_another_device():
    agent = DotAgent(PATH)
    agent._verify_device(PATH)
    with pytest.raises(DBusError, match="selected Timemore Dot"):
        agent._verify_device("/org/bluez/hci0/dev_AA_BB_CC_DD_EE_02")


@pytest.mark.parametrize(("bonded", "pairing_mode", "expected"), [
    (True, False, None),
    (False, False, "pairing_mode_required"),
    (False, True, None),
])
async def test_pairing_only_registers_a_local_agent_when_needed(bonded, pairing_mode, expected):
    bus = Mock(connect=AsyncMock(), call=AsyncMock())
    bus.call.return_value = SimpleNamespace(
        message_type=MessageType.METHOD_RETURN, body=[{"Bonded": Variant("b", bonded)}],
    )
    with patch("custom_components.timemore_dot.pairing.MessageBus", return_value=bus):
        assert await async_pair_dot(DEVICE, pairing_mode=pairing_mode) == expected
    requests = [record.args[0] for record in bus.call.await_args_list]
    if not bonded and pairing_mode:
        assert [request.member for request in requests] == ["GetAll", "RegisterAgent", "Pair"]
        assert requests[1].body == [AGENT, "DisplayYesNo"]
        assert requests[2].path == PATH
        assert bus.export.call_args.args[1].device_path == PATH
    else:
        assert [request.member for request in requests] == ["GetAll"]
        bus.export.assert_not_called()
    bus.disconnect.assert_called_once()


async def test_pairing_failure_cancels_only_selected_device():
    bus = Mock(connect=AsyncMock(), call=AsyncMock())
    bus.call.side_effect = [
        SimpleNamespace(message_type=MessageType.METHOD_RETURN, body=[{}]),
        SimpleNamespace(message_type=MessageType.METHOD_RETURN, body=[]),
        SimpleNamespace(
            message_type=MessageType.ERROR, error_name="org.bluez.Error.AuthenticationFailed",
            body=["Authentication Failed"],
        ),
        SimpleNamespace(message_type=MessageType.METHOD_RETURN, body=[]),
    ]
    with patch("custom_components.timemore_dot.pairing.MessageBus", return_value=bus):
        assert await async_pair_dot(DEVICE, pairing_mode=True) == "cannot_pair"
    cancel = bus.call.await_args.args[0]
    assert cancel.member == "CancelPairing"
    assert cancel.path == PATH
    bus.disconnect.assert_called_once()
