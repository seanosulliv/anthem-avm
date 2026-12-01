"""Device registry entries: the receiver, and Zone 2 as a device linked to it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)

from .const import DOMAIN

if TYPE_CHECKING:
    from . import AvmConfigEntry


def main_identifier(entry: AvmConfigEntry) -> tuple[str, str]:
    return (DOMAIN, entry.unique_id or entry.entry_id)


def zone_2_identifier(entry: AvmConfigEntry) -> tuple[str, str]:
    return (DOMAIN, f"{entry.unique_id or entry.entry_id}_zone_2")


def device_info(entry: AvmConfigEntry, zone: int = 1) -> DeviceInfo:
    state = entry.runtime_data.state
    if zone == 2:
        return DeviceInfo(
            identifiers={zone_2_identifier(entry)},
            manufacturer="Anthem",
            model=f"{state.get('IDM', 'AVM')} Zone 2",
            name=f"{entry.title} Zone 2",
            via_device=main_identifier(entry),
        )
    info = DeviceInfo(
        identifiers={main_identifier(entry)},
        manufacturer="Anthem",
        model=state.get("IDM"),
        name=entry.title,
        serial_number=state.get("GSN"),
        sw_version=state.get("IDS"),
        configuration_url=f"http://{entry.runtime_data.host}",
    )
    if mac := state.get("EMAC"):
        info["connections"] = {(CONNECTION_NETWORK_MAC, format_mac(mac))}
    return info
