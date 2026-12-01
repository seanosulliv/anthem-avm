"""Constants."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry

from .protocol import ZONES

DOMAIN = "anthem_avm"
CONF_ZONE_2 = "enable_zone_2"


def enabled_zones(entry: ConfigEntry) -> tuple[int, ...]:
    """The zones to create entities for."""
    return ZONES if entry.options.get(CONF_ZONE_2, True) else ZONES[:1]
