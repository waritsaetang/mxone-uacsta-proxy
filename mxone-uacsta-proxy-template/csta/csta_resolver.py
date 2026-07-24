from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .csta_parser import DeviceInfo, ParsedMessage

LOGGER = logging.getLogger(__name__)


TRUNK_ID_LENGTH = 10
GROUP_TYPES = {"acdGroup", "ctiGroup", "pbxGroup"}
MULTI_TERMINAL_TYPE = "multiTerminalExtension"


@dataclass
class DeviceResolution:
    requested_id: str
    kind: str
    monitor_ids: list[str]
    type_of_device: str | None = None
    csta_sub_type: str | None = None
    device_category: str | None = None
    named_device_types: str | None = None
    physical_devices: list[DeviceInfo] = field(default_factory=list)
    logical_response: ParsedMessage | None = None

    @property
    def is_trunk(self) -> bool:
        return self.kind == "trunk"


def looks_like_trunk_id(device_id: str) -> bool:
    return device_id.isdigit() and len(device_id) == TRUNK_ID_LENGTH


def resolution_from_logical_response(
    requested_id: str,
    logical_response: ParsedMessage,
    physical_devices: list[DeviceInfo] | None = None,
) -> DeviceResolution:
    fields = logical_response.fields
    type_of_device = _first(fields.get("typeOfDevice"))
    csta_sub_type = _first(fields.get("cstaSubTypeOfDevice"))
    device_category = _first(fields.get("deviceCategory"))
    named_device_types = _first(fields.get("namedDeviceTypes"))
    physicals = physical_devices or _physical_devices_from_response(logical_response)

    if type_of_device == MULTI_TERMINAL_TYPE:
        kind = "multi-terminal-extension"
        monitor_ids = [device.device_id for device in physicals if device.device_id.startswith("N<")]
        monitor_ids.append(requested_id)
    elif type_of_device in GROUP_TYPES or (device_category or "").lower() == "group":
        kind = "group"
        monitor_ids = [requested_id]
    elif type_of_device:
        kind = type_of_device
        monitor_ids = [requested_id]
    else:
        kind = "internal"
        monitor_ids = [requested_id]

    return DeviceResolution(
        requested_id=requested_id,
        kind=kind,
        monitor_ids=monitor_ids,
        type_of_device=type_of_device,
        csta_sub_type=csta_sub_type,
        device_category=device_category,
        named_device_types=named_device_types,
        physical_devices=physicals,
        logical_response=logical_response,
    )


def trunk_resolution(device_id: str) -> DeviceResolution:
    return DeviceResolution(
        requested_id=device_id,
        kind="trunk",
        monitor_ids=[device_id],
        type_of_device="trunk",
    )


def _physical_devices_from_response(response: ParsedMessage) -> list[DeviceInfo]:
    return [device for device in response.devices if device.device_id.startswith("N<")]


def _first(value: object) -> str | None:
    if isinstance(value, list):
        return str(value[0]) if value else None
    return str(value) if value is not None else None
