"""The infrared remote's buttons, sent over the network."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    DEFAULT_DELAY_SECS,
    RemoteEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AvmConfigEntry
from .entity import AvmEntity
from .protocol import REMOTE_KEYS


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AvmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([AvmRemote(entry)])


class AvmRemote(AvmEntity, RemoteEntity):
    _attr_translation_key = "remote"

    def __init__(self, entry: AvmConfigEntry) -> None:
        super().__init__(entry, "remote")

    @property
    def is_on(self) -> bool:
        return self.client.is_on(1)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._run(self.client.set("Z1POW", 1))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._run(self.client.set("Z1POW", 0))

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        commands = list(command)
        # Check everything first so a typo does not leave a half-run sequence.
        if unknown := [c for c in commands if c.lower() not in REMOTE_KEYS]:
            raise ServiceValidationError(
                f"Unknown remote key(s): {', '.join(unknown)}. "
                f"Valid keys: {', '.join(REMOTE_KEYS)}"
            )
        repeats = kwargs.get(ATTR_NUM_REPEATS, 1)
        delay = kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS)
        for index, name in enumerate(commands * repeats):
            if index:
                await asyncio.sleep(delay)
            await self._run(self.client.press(name))
