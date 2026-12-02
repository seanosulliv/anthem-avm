"""Volume, tone, balance, speaker levels, lip sync and panel brightness."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AvmConfigEntry
from .entity import AvmEntity, AvmInputEntity
from .protocol import LEVEL_CHANNELS


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AvmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    entities: list[NumberEntity] = [
        AvmVolume(entry),
        AvmNumber(entry, "bass", "Z1TON0", -10, 10, 0.5, "dB"),
        AvmNumber(entry, "treble", "Z1TON1", -10, 10, 0.5, "dB"),
        AvmNumber(entry, "balance", "Z1BAL", -5, 5, 0.5, "dB"),
        AvmBrightness(entry),
        AvmLipSync(entry),
    ]
    for channel, name in LEVEL_CHANNELS.items():
        maximum = 0 if name == "lfe" else 10
        level = AvmNumber(
            entry, f"level_{name}", f"Z1LEV{channel}", -10, maximum, 0.5, "dB"
        )
        # Show the common speakers; the rest can be enabled per layout.
        level._attr_entity_registry_enabled_default = name in (
            "front",
            "center",
            "surround",
            "subwoofer",
        )
        entities.append(level)
    async_add_entities(entities)


class AvmNumber(AvmEntity, NumberEntity):
    """A main zone number; only adjustable while the zone is on."""

    _attr_mode = NumberMode.SLIDER
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        entry: AvmConfigEntry,
        key: str,
        command: str,
        minimum: float,
        maximum: float,
        step: float,
        unit: str,
    ) -> None:
        super().__init__(entry, key)
        self.command = command
        self._attr_translation_key = key
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.client.is_on(1)
            and self.command in self.client.state
        )

    @property
    def native_value(self) -> float | None:
        return self.client.get_float(self.command)

    async def async_set_native_value(self, value: float) -> None:
        # "+ 0.0" turns -0.0 into 0.0, which the receiver accepts.
        await self._run(self.client.set(self.command, f"{value + 0.0:.1f}"))


class AvmVolume(AvmNumber):
    """Main zone volume in dB, limited to the receiver's maximum."""

    _attr_entity_category = None

    def __init__(self, entry: AvmConfigEntry) -> None:
        super().__init__(entry, "volume_db", "Z1VOL", -90, 10, 0.5, "dB")

    @property
    def native_max_value(self) -> float:
        maximum = self.client.get_float("GCMMV")
        return 10 if maximum is None else maximum


class AvmBrightness(AvmEntity, NumberEntity):
    _attr_translation_key = "front_panel_brightness"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, entry: AvmConfigEntry) -> None:
        super().__init__(entry, "front_panel_brightness")

    @property
    def native_value(self) -> int | None:
        return self.client.get_int("GCFPB")

    async def async_set_native_value(self, value: float) -> None:
        await self._run(self.client.set("GCFPB", round(value)))


class AvmLipSync(AvmInputEntity, NumberEntity):
    _setting = "LS"
    _attr_translation_key = "lip_sync"
    _attr_native_min_value = 0
    _attr_native_max_value = 500
    _attr_native_step = 5
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS

    def __init__(self, entry: AvmConfigEntry) -> None:
        super().__init__(entry, "lip_sync")

    @property
    def native_value(self) -> int | None:
        return self.client.get_int(self.input_key)

    async def async_set_native_value(self, value: float) -> None:
        await self._run(self.client.set(self.input_key, round(value)))
