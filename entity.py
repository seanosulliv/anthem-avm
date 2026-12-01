"""Shared entity code."""

from __future__ import annotations

from collections.abc import Awaitable

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity

from . import AvmConfigEntry
from .device import device_info
from .protocol import AvmError


class AvmEntity(Entity):
    """An entity that mirrors the client's state."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: AvmConfigEntry, key: str, zone: int = 1) -> None:
        self.client = entry.runtime_data
        unique_id = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{unique_id}_{key}"
        self._attr_device_info = device_info(entry, zone)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.client.add_listener(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return self.client.connected

    async def _run(self, action: Awaitable[None]) -> None:
        """Run a client call, turning failures into errors shown in the UI."""
        try:
            await action
        except AvmError as err:
            raise HomeAssistantError(str(err)) from err


class AvmInputEntity(AvmEntity):
    """A setting stored per input; it follows the main zone's current input."""

    _setting: str

    @property
    def input_key(self) -> str:
        return f"IS{self.client.get_int('Z1INP')}{self._setting}"

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.client.is_on(1)
            and self.input_key in self.client.state
        )

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        number = self.client.get_int("Z1INP")
        return {"input": self.client.inputs().get(number)}
