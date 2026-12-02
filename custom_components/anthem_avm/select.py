"""Input, sound mode and Dolby post-processing."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AvmConfigEntry
from .const import enabled_zones
from .entity import AvmEntity, AvmInputEntity
from .protocol import DOLBY_MODES, SOUND_MODES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AvmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [
            *(AvmInput(entry, zone) for zone in enabled_zones(entry)),
            AvmSoundMode(entry),
            AvmDolby(entry),
        ]
    )


class AvmInput(AvmEntity, SelectEntity):
    """The input a zone is playing, using the names set on the receiver."""

    def __init__(self, entry: AvmConfigEntry, zone: int) -> None:
        key = "input" if zone == 1 else f"zone_{zone}_input"
        super().__init__(entry, key, zone)
        self._attr_translation_key = key
        self.zone = zone

    @property
    def available(self) -> bool:
        return super().available and self.client.is_on(self.zone)

    @property
    def options(self) -> list[str]:
        return list(self.client.inputs().values())

    @property
    def current_option(self) -> str | None:
        return self.client.inputs().get(self.client.get_int(f"Z{self.zone}INP"))

    async def async_select_option(self, option: str) -> None:
        number = next(
            (n for n, name in self.client.inputs().items() if name == option), None
        )
        if number is None:  # the input was renamed or removed a moment ago
            raise ServiceValidationError(f"Unknown input: {option}")
        await self._run(self.client.set(f"Z{self.zone}INP", number))


class AvmSoundMode(AvmEntity, SelectEntity):
    _attr_translation_key = "sound_mode"
    _attr_options = list(SOUND_MODES.values())

    def __init__(self, entry: AvmConfigEntry) -> None:
        super().__init__(entry, "sound_mode")

    @property
    def available(self) -> bool:
        return super().available and self.client.is_on(1)

    @property
    def current_option(self) -> str | None:
        return SOUND_MODES.get(self.client.get_int("Z1ALM"))

    async def async_select_option(self, option: str) -> None:
        code = next(code for code, name in SOUND_MODES.items() if name == option)
        await self._run(self.client.set("Z1ALM", code))


class AvmDolby(AvmInputEntity, SelectEntity):
    _setting = "DV"
    _attr_translation_key = "dolby_post_processing"
    _attr_options = list(DOLBY_MODES.values())

    def __init__(self, entry: AvmConfigEntry) -> None:
        super().__init__(entry, "dolby_post_processing")

    @property
    def current_option(self) -> str | None:
        return DOLBY_MODES.get(self.client.get_int(self.input_key))

    async def async_select_option(self, option: str) -> None:
        code = next(code for code, name in DOLBY_MODES.items() if name == option)
        await self._run(self.client.set(self.input_key, code))
