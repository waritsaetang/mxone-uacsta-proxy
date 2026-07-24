from __future__ import annotations

import logging
import socket
from dataclasses import dataclass

from .csta_client import CstaClient
from .csta_parser import ParsedMessage, message_summary, parse_packet
from .phone_manager import PhoneManager
from .trunk_state import TrunkSnapshot, TrunkStateManager

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class TrunkMonitorConfig:
    host: str
    trunk_id: str
    port: int = 8882
    timeout: float = 10.0
    first_invoke_id: int = 1
    request_capabilities: bool = True
    snapshot_after_monitor: bool = False


class TrunkMonitorService:
    """Monitor one MX-ONE trunk and broadcast state to configured phones."""

    def __init__(self, config: TrunkMonitorConfig, phones: PhoneManager) -> None:
        self.config = config
        self.phones = phones
        self.state = TrunkStateManager(config.trunk_id)
        self.client = CstaClient(
            config.host,
            port=config.port,
            timeout=config.timeout,
            first_invoke_id=config.first_invoke_id,
        )

    def run_forever(self) -> None:
        self.client.connect()
        try:
            self._startup()
            consecutive_timeouts = 0
            while True:
                try:
                    message = self._receive()
                except (TimeoutError, socket.timeout):
                    consecutive_timeouts += 1
                    LOGGER.debug(
                        "no uaCSTA event within %.1f seconds; still listening",
                        self.config.timeout,
                    )
                    if consecutive_timeouts >= 6:
                        self._keepalive()
                        consecutive_timeouts = 0
                    continue
                consecutive_timeouts = 0
                self._handle_message(message)
        finally:
            self.client.disconnect()

    def _startup(self) -> None:
        LOGGER.info("starting MX-ONE trunk monitor for %s", self.config.trunk_id)
        self._send_and_receive(lambda: self.client.get_switching_devices("00000"))
        self._send_and_receive(self.client.system_register)
        self._send_and_receive(lambda: self.client.request_system_status(0))
        if self.config.request_capabilities:
            self._send_and_receive(self.client.get_switching_caps)

        sent = self.client.monitor_start_device_number(self.config.trunk_id)
        LOGGER.info("sent MonitorStart invoke=%s trunk=%s", sent.invoke_id, self.config.trunk_id)
        monitor_response = self._receive()
        snapshot = self._handle_message(monitor_response)
        if monitor_response.name == "CSTAErrorCode":
            raise RuntimeError(
                f"MonitorStart failed for trunk {self.config.trunk_id}: "
                f"{monitor_response.fields.get('operation')}"
            )
        if snapshot is not None:
            LOGGER.info("monitor active: %s", snapshot.as_dict())

        if self.config.snapshot_after_monitor:
            sent = self.client.snapshot_device_number(self.config.trunk_id)
            LOGGER.info("sent SnapshotDevice invoke=%s trunk=%s", sent.invoke_id, self.config.trunk_id)
            self._handle_message(self._receive())

    def _send_and_receive(self, sender) -> ParsedMessage:
        sent = sender()
        LOGGER.info("sent invoke=%s length=%s", sent.invoke_id, len(sent.raw))
        message = self._receive()
        if message.name == "CSTAErrorCode":
            LOGGER.warning("startup request returned CSTAErrorCode: %s", message.fields)
        return message

    def _receive(self) -> ParsedMessage:
        packet = self.client.receive_packet()
        message = parse_packet(packet)
        LOGGER.info("received %s", message_summary(message))
        if message.is_event:
            self.client.events.dispatch(message)
        return message

    def _keepalive(self) -> None:
        LOGGER.info("sending CSTA keepalive RequestSystemStatus trunk=%s", self.config.trunk_id)
        try:
            self.client.request_system_status(0)
            message = self._receive()
        except (ConnectionError, OSError, TimeoutError, socket.timeout) as exc:
            raise RuntimeError(f"CSTA keepalive failed for trunk {self.config.trunk_id}") from exc
        self._handle_message(message)

    def _handle_message(self, message: ParsedMessage) -> TrunkSnapshot | None:
        snapshot = self.state.update(message)
        if snapshot is None:
            return None
        results = self.phones.broadcast(snapshot)
        failed = [result for result in results if not result.ok]
        if failed:
            LOGGER.warning(
                "broadcasted trunk=%s status=%s with %s failed endpoint(s)",
                snapshot.trunk_id,
                snapshot.status,
                len(failed),
            )
        else:
            LOGGER.info(
                "broadcasted trunk=%s status=%s calls=%s endpoints=%s",
                snapshot.trunk_id,
                snapshot.status,
                snapshot.active_call_count,
                len(results),
            )
        return snapshot
