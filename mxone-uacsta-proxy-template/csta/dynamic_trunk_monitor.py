from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

from .phone_manager import CompositePhoneManager
from .trunk_monitor_service import TrunkMonitorConfig, TrunkMonitorService

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DynamicTrunkMonitorConfig:
    host: str
    port: int = 8882
    timeout: float = 10.0
    request_capabilities: bool = True
    snapshot_after_monitor: bool = False


class DynamicTrunkMonitorManager:
    """Start one MX-ONE monitor per trunk discovered from SIP subscriptions."""

    def __init__(self, config: DynamicTrunkMonitorConfig, phones: CompositePhoneManager) -> None:
        self.config = config
        self.phones = phones
        self._lock = threading.Lock()
        self._threads: dict[str, threading.Thread] = {}

    @property
    def trunk_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(sorted(self._threads))

    def ensure_trunk(self, trunk_id: str) -> None:
        trunk_id = trunk_id.strip()
        if not trunk_id:
            return
        with self._lock:
            if trunk_id in self._threads:
                return
            thread = threading.Thread(
                target=self._run_trunk,
                args=(trunk_id,),
                name=f"mxone-trunk-{trunk_id}",
                daemon=True,
            )
            self._threads[trunk_id] = thread
            thread.start()
        LOGGER.info("started dynamic MX-ONE monitor for trunk=%s", trunk_id)

    def _run_trunk(self, trunk_id: str) -> None:
        monitor_config = TrunkMonitorConfig(
            host=self.config.host,
            port=self.config.port,
            trunk_id=trunk_id,
            timeout=self.config.timeout,
            request_capabilities=self.config.request_capabilities,
            snapshot_after_monitor=self.config.snapshot_after_monitor,
        )
        service = TrunkMonitorService(monitor_config, self.phones)
        while True:
            try:
                service.run_forever()
            except Exception as exc:
                if "invalidDeviceID" in str(exc):
                    LOGGER.error(
                        "dynamic trunk monitor rejected invalid trunk=%s; not retrying",
                        trunk_id,
                    )
                    with self._lock:
                        self._threads.pop(trunk_id, None)
                    return
                LOGGER.exception("dynamic trunk monitor failed for trunk=%s; restarting", trunk_id)
                time.sleep(5.0)
