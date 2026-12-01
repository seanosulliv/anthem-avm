"""One media player per zone."""

from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AvmConfigEntry
from .const import enabled_zones
from .entity import AvmEntity
from .protocol import SOUND_MODES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AvmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(AvmZone(entry, zone) for zone in enabled_zones(entry))


class AvmZone(AvmEntity, MediaPlayerEntity):
    _attr_device_class = MediaPlayerDeviceClass.RECEIVER

    def __init__(self, entry: AvmConfigEntry, zone: int) -> None:
        super().__init__(entry, f"zone_{zone}", zone)
        self.zone = zone
        if zone == 1:
            self._attr_translation_key = "zone_1"
        else:
            self._attr_name = None  # named after its own device
        features = (
            MediaPlayerEntityFeature.TURN_ON
            | MediaPlayerEntityFeature.TURN_OFF
            | MediaPlayerEntityFeature.VOLUME_SET
            | MediaPlayerEntityFeature.VOLUME_STEP
            | MediaPlayerEntityFeature.VOLUME_MUTE
            | MediaPlayerEntityFeature.SELECT_SOURCE
        )
        if zone == 1:
            features |= MediaPlayerEntityFeature.SELECT_SOUND_MODE
        self._attr_supported_features = features

    def _key(self, name: str) -> str:
        return f"Z{self.zone}{name}"

    @property
    def state(self) -> MediaPlayerState:
        return (
            MediaPlayerState.ON
            if self.client.is_on(self.zone)
            else MediaPlayerState.OFF
        )

    @property
    def volume_level(self) -> float | None:
        percent = self.client.get_int(self._key("PVOL"))
        return None if percent is None else percent / 100

    @property
    def is_volume_muted(self) -> bool | None:
        mute = self.client.get_int(self._key("MUT"))
        return None if mute is None else mute == 1

    @property
    def source_list(self) -> list[str]:
        return list(self.client.inputs().values())

    @property
    def source(self) -> str | None:
        return self.client.inputs().get(self.client.get_int(self._key("INP")))

    @property
    def media_title(self) -> str | None:
        return self.source

    @property
    def sound_mode_list(self) -> list[str] | None:
        return list(SOUND_MODES.values()) if self.zone == 1 else None

    @property
    def sound_mode(self) -> str | None:
        if self.zone != 1:
            return None
        return SOUND_MODES.get(self.client.get_int("Z1ALM"))

    @property
    def extra_state_attributes(self) -> dict[str, float | None]:
        return {"volume_db": self.client.get_float(self._key("VOL"))}

    async def async_turn_on(self) -> None:
        await self._run(self.client.set(self._key("POW"), 1))

    async def async_turn_off(self) -> None:
        await self._run(self.client.set(self._key("POW"), 0))

    async def async_set_volume_level(self, volume: float) -> None:
        await self._run(self.client.set(self._key("PVOL"), round(volume * 100)))

    async def async_volume_up(self) -> None:
        await self._step_volume(0.5)

    async def async_volume_down(self) -> None:
        await self._step_volume(-0.5)

    async def _step_volume(self, step: float) -> None:
        current = self.client.get_float(self._key("VOL"))
        if current is None:
            return
        maximum = self.client.get_float("GCMMV" if self.zone == 1 else "GCZ2MMV")
        target = max(-90.0, current + step)
        if maximum is not None:
            target = min(target, maximum)
        await self._run(self.client.set(self._key("VOL"), f"{target:.1f}"))

    async def async_mute_volume(self, mute: bool) -> None:
        await self._run(self.client.set(self._key("MUT"), int(mute)))

    async def async_select_source(self, source: str) -> None:
        for number, name in self.client.inputs().items():
            if name == source:
                await self._run(self.client.set(self._key("INP"), number))
                return
        self._invalid("source", source)

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        for code, name in SOUND_MODES.items():
            if name == sound_mode:
                await self._run(self.client.set("Z1ALM", code))
                return
        self._invalid("sound mode", sound_mode)

    def _invalid(self, what: str, value: str) -> None:
        raise ServiceValidationError(f"Unknown {what}: {value}")
