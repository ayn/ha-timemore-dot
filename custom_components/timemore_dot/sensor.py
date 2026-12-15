"""Live local readings from a Timemore Dot."""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import PERCENTAGE, UnitOfMass, UnitOfTime
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DOMAIN, Scale

SENSORS = (
    SensorEntityDescription(
        key="weight", translation_key="weight", device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
    ),
    SensorEntityDescription(key="flow", translation_key="flow", native_unit_of_measurement="g/s"),
    SensorEntityDescription(
        key="timer", translation_key="timer", device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
    ),
    SensorEntityDescription(
        key="battery", translation_key="battery", device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
    ),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(DotSensor(entry.runtime_data, desc) for desc in SENSORS)


class DotSensor(CoordinatorEntity[Scale], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, scale, description):
        super().__init__(scale)
        self.entity_description = description
        self._attr_unique_id = f"{scale.address}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, scale.address)},
            connections={(CONNECTION_BLUETOOTH, scale.address)},
            manufacturer="Timemore",
            name="Timemore Dot",
            model="Black Mirror Dot (TES017)",
        )

    @property
    def native_value(self):
        data = self.coordinator.data
        key = self.entity_description.key
        if data is None or (key in ("weight", "flow") and data.unit != 0):
            return None
        return getattr(data, key)

    @property
    def available(self):
        return super().available and self.native_value is not None
