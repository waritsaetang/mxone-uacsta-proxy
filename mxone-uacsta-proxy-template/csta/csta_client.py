from __future__ import annotations

import logging
from dataclasses import dataclass, field

from . import csta_messages
from .csta_events import Callback, EventDispatcher
from .csta_packet import CstaPacket, hex_dump
from .csta_parser import ParsedMessage, parse_packet
from .csta_resolver import DeviceResolution, looks_like_trunk_id, resolution_from_logical_response, trunk_resolution
from .csta_transport import CstaTransport

LOGGER = logging.getLogger(__name__)


@dataclass
class SentPacket:
    invoke_id: str
    xml: str
    raw: bytes


@dataclass
class CstaClient:
    host: str
    port: int = 8882
    timeout: float = 10.0
    first_invoke_id: int = 1
    transport: CstaTransport = field(init=False)
    events: EventDispatcher = field(default_factory=EventDispatcher, init=False)
    _next_invoke_id: int = field(init=False)

    def __post_init__(self) -> None:
        self.transport = CstaTransport(self.host, self.port, self.timeout)
        self._next_invoke_id = self.first_invoke_id

    def connect(self) -> None:
        self.transport.connect()

    def disconnect(self) -> None:
        self.transport.close()

    def on(self, event_name: str, callback: Callback) -> None:
        self.events.on(event_name, callback)

    def get_switching_devices(self, device: str) -> SentPacket:
        return self.send_xml(csta_messages.get_switching_function_devices(device))

    def get_logical_device_information(self, device: str) -> SentPacket:
        return self.send_xml(csta_messages.get_logical_device_information(device))

    def system_register(self) -> SentPacket:
        return self.send_xml(csta_messages.system_register())

    def request_system_status(self, register_id: int | str = 0) -> SentPacket:
        return self.send_xml(csta_messages.request_system_status(register_id))

    def get_switching_caps(self) -> SentPacket:
        return self.send_xml(csta_messages.get_switching_function_caps())

    def monitor_start(self, device: str, *, full_filter: bool = False) -> SentPacket:
        return self.send_xml(csta_messages.monitor_start(device, full_filter=full_filter))

    def monitor_start_device_number(self, device: str) -> SentPacket:
        return self.send_xml(csta_messages.monitor_start_device_number(device))

    def snapshot_device(self, device: str) -> SentPacket:
        return self.send_xml(csta_messages.snapshot_device(device))

    def snapshot_device_number(self, device: str) -> SentPacket:
        return self.send_xml(csta_messages.snapshot_device_number(device))

    def resolve_device(self, device: str) -> DeviceResolution:
        self.get_logical_device_information(device)
        logical = self.wait_event()
        if logical.name != "CSTAErrorCode":
            physical_devices = []
            if logical.fields.get("typeOfDevice") == "multiTerminalExtension":
                self.get_switching_devices(device)
                response = self.wait_event()
                while response.name != "SwitchingFunctionDevices":
                    if response.name == "CSTAErrorCode":
                        break
                    response = self.wait_event()
                if response.name == "SwitchingFunctionDevices":
                    physical_devices = response.devices
            return resolution_from_logical_response(device, logical, physical_devices)

        if looks_like_trunk_id(device):
            return trunk_resolution(device)
        return DeviceResolution(requested_id=device, kind="unknown", monitor_ids=[device])

    def monitor_resolved_device(self, resolution: DeviceResolution) -> list[SentPacket]:
        sent_packets: list[SentPacket] = []
        if resolution.is_trunk:
            sent_packets.append(self.monitor_start_device_number(resolution.requested_id))
            return sent_packets

        for monitor_id in resolution.monitor_ids:
            full_filter = monitor_id == resolution.requested_id
            sent_packets.append(self.monitor_start(monitor_id, full_filter=full_filter))
        return sent_packets

    def wait_event(self) -> ParsedMessage:
        packet = self.receive_packet()
        parsed = parse_packet(packet)
        if parsed.is_event:
            self.events.dispatch(parsed)
        return parsed

    def receive_packet(self) -> CstaPacket:
        return self.transport.receive_packet()

    def send_xml(self, xml: str) -> SentPacket:
        invoke_id = self._allocate_invoke_id()
        raw = self.transport.send_packet(invoke_id, xml)
        LOGGER.debug("outgoing invoke=%s length=%s\n%s", invoke_id, len(raw), xml)
        return SentPacket(invoke_id=invoke_id, xml=xml, raw=raw)

    def run_startup_sequence(self, device: str = "9388") -> list[ParsedMessage]:
        responses: list[ParsedMessage] = []
        startup = csta_messages.startup_messages(device)
        for message in startup[:6]:
            sent = self.send_xml(message.xml)
            LOGGER.info("sent %s invoke=%s length=%s", message.name, sent.invoke_id, len(sent.raw))
            responses.append(self.wait_event())

            if message.name == "GetSwitchingFunctionDevices" and message.xml.endswith(
                f">{device}</requestedDeviceID> </GetSwitchingFunctionDevices>"
            ):
                while responses[-1].name != "SwitchingFunctionDevices":
                    responses.append(self.wait_event())

        physical_devices = [
            parsed_device.device_id
            for response in responses
            if response.name == "SwitchingFunctionDevices"
            for parsed_device in response.devices
            if parsed_device.device_id.startswith("N<")
        ]
        if not physical_devices:
            physical_devices = [f"N<{device}!4>", f"N<{device}!3>", f"N<{device}!2>"]

        monitor_xml = [
            csta_messages.monitor_start(physical_device)
            for physical_device in physical_devices
        ]
        monitor_xml.append(csta_messages.monitor_start(device, full_filter=True))
        for xml in monitor_xml:
            sent = self.send_xml(xml)
            LOGGER.info("sent MonitorStart invoke=%s length=%s", sent.invoke_id, len(sent.raw))
        return responses

    def _allocate_invoke_id(self) -> str:
        invoke_id = f"{self._next_invoke_id:04d}"
        self._next_invoke_id = (self._next_invoke_id + 1) % 10000
        return invoke_id

    @staticmethod
    def hex_dump(data: bytes) -> str:
        return hex_dump(data)
