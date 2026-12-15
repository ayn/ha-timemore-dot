"""Controls for a Timemore Dot."""

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import Scale


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([TareButton(entry.runtime_data)])


class TareButton(CoordinatorEntity[Scale], ButtonEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "tare"
    _attr_icon = "mdi:scale-balance"

    def __init__(self, scale):
        super().__init__(scale)
        self._attr_unique_id = f"{scale.address}_tare"
        self._attr_device_info = scale.device_info

    @property
    def available(self):
        return self.coordinator.connected and self.coordinator.data is not None

    async def async_press(self):
        await self.coordinator.async_tare()
