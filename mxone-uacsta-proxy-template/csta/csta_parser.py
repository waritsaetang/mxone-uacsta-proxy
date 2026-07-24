from __future__ import annotations

import re
import xml.dom.minidom as minidom
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

from .csta_packet import CstaPacket


ROOT_RE = re.compile(r"<([A-Za-z_][\w.-]*)\b")


@dataclass
class DeviceInfo:
    device_id: str
    directory_number: str | None = None
    device_type: str | None = None
    logical_name: str | None = None
    monitor_cross_ref_id: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)


@dataclass
class ParsedMessage:
    invoke_id: str
    name: str
    xml: str
    fields: dict[str, Any] = field(default_factory=dict)
    devices: list[DeviceInfo] = field(default_factory=list)
    is_event: bool = False


EVENT_NAMES = {
    "DeliveredEvent",
    "EstablishedEvent",
    "ConnectionClearedEvent",
    "FailedEvent",
    "ServiceInitiatedEvent",
    "OriginatedEvent",
    "HeldEvent",
    "RetrievedEvent",
    "NetworkReachedEvent",
    "QueuedEvent",
    "DivertedEvent",
    "OutOfServiceEvent",
    "DeviceCapsChangedEvent",
    "PrivateEvent",
}


def parse_packet(packet: CstaPacket) -> ParsedMessage:
    return parse_xml(packet.xml, packet.invoke_id)


def parse_xml(xml: str, invoke_id: str = "") -> ParsedMessage:
    name = root_name(xml)
    root = _try_parse(xml)
    fields: dict[str, Any] = {}
    devices: list[DeviceInfo] = []
    if root is not None:
        fields = _flatten(root)
        devices = _parse_devices(root)
        if name == "MonitorStartResponse":
            mcrid = _first_text(root, "monitorCrossRefID")
            if mcrid:
                devices.append(DeviceInfo(device_id="", monitor_cross_ref_id=mcrid))
    return ParsedMessage(
        invoke_id=invoke_id,
        name=name,
        xml=xml,
        fields=fields,
        devices=devices,
        is_event=name in EVENT_NAMES or name.endswith("Event"),
    )


def root_name(xml: str) -> str:
    body = re.sub(r"^\s*<\?xml[^>]*\?>", "", xml, count=1).lstrip()
    match = ROOT_RE.search(body)
    return match.group(1) if match else ""


def pretty_xml(xml_text: str) -> str:
    try:
        parsed = minidom.parseString(xml_text.encode("utf-8"))
        return parsed.toprettyxml(indent="  ")
    except Exception:
        return xml_text


def message_summary(message: ParsedMessage) -> str:
    parts = [f"name={message.name}", f"invoke={message.invoke_id}"]
    for key in (
        "monitorCrossRefID",
        "serviceCrossRefID",
        "callID",
        "deviceID",
        "deviceIdentifier",
        "localConnectionInfo",
        "cause",
        "operation",
        "typeOfDevice",
        "cstaSubTypeOfDevice",
    ):
        value = message.fields.get(key)
        if value is None:
            continue
        if isinstance(value, list):
            value = ",".join(str(item) for item in value)
        parts.append(f"{key}={value}")
    return " ".join(parts)


def _try_parse(xml: str) -> ET.Element | None:
    try:
        return ET.fromstring(xml)
    except ET.ParseError:
        return None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _flatten(root: ET.Element) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    counts: dict[str, int] = {}
    for elem in root.iter():
        if elem is root:
            continue
        key = _local(elem.tag)
        text = (elem.text or "").strip()
        if not text:
            continue
        counts[key] = counts.get(key, 0) + 1
        if key in fields:
            if not isinstance(fields[key], list):
                fields[key] = [fields[key]]
            fields[key].append(text)
        else:
            fields[key] = text
    return fields


def _parse_devices(root: ET.Element) -> list[DeviceInfo]:
    devices: list[DeviceInfo] = []
    for elem in root.iter():
        if _local(elem.tag) != "device":
            continue
        device_id = _first_text(elem, "deviceID") or (elem.text or "").strip()
        if not device_id:
            continue
        devices.append(
            DeviceInfo(
                device_id=device_id,
                directory_number=_directory_number(device_id),
                device_type=_first_text(elem, "namedDeviceTypes")
                or _first_text(elem, "deviceCategory")
                or _first_text(elem, "typeOfDevice"),
                logical_name=_first_text(elem, "deviceModelName"),
                attributes=_flatten(elem),
            )
        )
    for tag in ("deviceID", "deviceIdentifier", "snapshotObject", "deviceObject"):
        for elem in root.iter():
            if _local(elem.tag) == tag:
                text = (elem.text or "").strip()
                if text and all(device.device_id != text for device in devices):
                    devices.append(
                        DeviceInfo(device_id=text, directory_number=_directory_number(text))
                    )
    return devices


def _first_text(root: ET.Element, local_name: str) -> str | None:
    for elem in root.iter():
        if _local(elem.tag) == local_name:
            text = (elem.text or "").strip()
            if text:
                return text
    return None


def _directory_number(device_id: str) -> str | None:
    match = re.search(r"N<(\d+)", device_id)
    if match:
        return match.group(1)
    return device_id if device_id.isdigit() else None
