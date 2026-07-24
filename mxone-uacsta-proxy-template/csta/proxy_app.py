from __future__ import annotations

import logging
import threading
import time

from .app_config import AppConfig
from .dynamic_trunk_monitor import DynamicTrunkMonitorConfig, DynamicTrunkMonitorManager
from .phone_manager import CompositePhoneManager
from .sip_lamp_server import SipLampServer

LOGGER = logging.getLogger(__name__)


def run_proxy(config: AppConfig, stop_event: threading.Event | None = None) -> None:
    stop_event = stop_event or threading.Event()
    phones = CompositePhoneManager()
    monitor_manager = DynamicTrunkMonitorManager(
        DynamicTrunkMonitorConfig(
            host=config.mxone.host,
            port=config.mxone.csta_port,
            timeout=10.0,
            request_capabilities=True,
            snapshot_after_monitor=False,
        ),
        phones,
    )
    sip_lamp = SipLampServer(
        listen_ip=config.sip.listen_ip,
        listen_port=config.sip.listen_port,
        server_ip=_server_ip_for_via(config),
        on_trunk_subscribed=monitor_manager.ensure_trunk,
    )
    phones.add_manager(sip_lamp)
    sip_lamp.start()
    LOGGER.info(
        "%s started; MX-ONE=%s:%s SIP=%s:%s",
        config.name,
        config.mxone.host,
        config.mxone.csta_port,
        config.sip.listen_ip,
        config.sip.listen_port,
    )
    try:
        while not stop_event.is_set():
            time.sleep(1.0)
    finally:
        sip_lamp.close()
        LOGGER.info("%s stopped", config.name)


def _server_ip_for_via(config: AppConfig) -> str | None:
    if config.sip.listen_ip and config.sip.listen_ip != "0.0.0.0":
        return config.sip.listen_ip
    return None
