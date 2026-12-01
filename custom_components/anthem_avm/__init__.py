"""Anthem AVM / MRX x40 integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import CONF_ZONE_2
from .device import device_info, zone_2_identifier
from .protocol import AvmClient, AvmError

PLATFORMS = [
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.REMOTE,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

type AvmConfigEntry = ConfigEntry[AvmClient]


async def async_setup_entry(hass: HomeAssistant, entry: AvmConfigEntry) -> bool:
    client = AvmClient(entry.data[CONF_HOST], entry.data[CONF_PORT])
    try:
        await client.start()
    except AvmError as err:
        raise ConfigEntryNotReady(str(err)) from err
    entry.runtime_data = client
    # Create the receiver's device first, so Zone 2 can link to it.
    devices = dr.async_get(hass)
    devices.async_get_or_create(config_entry_id=entry.entry_id, **device_info(entry))
    if not entry.options.get(CONF_ZONE_2, True):
        # Zone 2 is hidden: remove it rather than leave unavailable entities.
        registry = er.async_get(hass)
        for item in er.async_entries_for_config_entry(registry, entry.entry_id):
            if item.unique_id.endswith(("_zone_2", "_zone_2_input")):
                registry.async_remove(item.entity_id)
        if device := devices.async_get_device(identifiers={zone_2_identifier(entry)}):
            devices.async_remove_device(device.id)
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await client.stop()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AvmConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.stop()
    return unloaded
