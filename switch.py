"""Anthem Room Correction on/off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AvmConfigEntry
from .entity import AvmInputEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AvmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([AvmRoomCorrection(entry)])


class AvmRoomCorrection(AvmInputEntity, SwitchEntity):
    _setting = "ARC"
    _attr_translation_key = "room_correction"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: AvmConfigEntry) -> None:
        super().__init__(entry, "room_correction")

    @property
    def is_on(self) -> bool:
        return self.client.get_int(self.input_key) == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._run(self.client.set(self.input_key, 1))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._run(self.client.set(self.input_key, 0))
