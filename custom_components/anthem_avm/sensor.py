"""What the main zone is currently receiving."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AvmConfigEntry
from .entity import AvmEntity
from .protocol import AvmClient


def _text(key: str) -> Callable[[AvmClient], str | None]:
    return lambda client: client.state.get(key) or None


def _resolution(client: AvmClient) -> str | None:
    width, height = client.get_int("Z1IRH"), client.get_int("Z1IRV")
    return f"{width}x{height}" if width and height else None


def _sample_rate(client: AvmClient) -> str | None:
    rate = client.get_int("Z1SRT")
    return f"{rate} kHz" if rate else None


SENSORS: dict[str, Callable[[AvmClient], str | None]] = {
    "audio_format": _text("Z1AIN"),
    "audio_rate": _text("Z1AIR"),
    "sample_rate": _sample_rate,
    "video_resolution": _resolution,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AvmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(AvmSensor(entry, key) for key in SENSORS)


class AvmSensor(AvmEntity, SensorEntity):
    def __init__(self, entry: AvmConfigEntry, key: str) -> None:
        super().__init__(entry, key)
        self._attr_translation_key = key
        self._value = SENSORS[key]

    @property
    def available(self) -> bool:
        return super().available and self.client.is_on(1)

    @property
    def native_value(self) -> str | None:
        return self._value(self.client)
