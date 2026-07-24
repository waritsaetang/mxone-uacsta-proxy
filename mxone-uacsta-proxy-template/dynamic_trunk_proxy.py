from __future__ import annotations

import argparse
import logging
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from csta.dynamic_trunk_monitor import DynamicTrunkMonitorConfig, DynamicTrunkMonitorManager
from csta.phone_manager import CompositePhoneManager
from csta.sip_lamp_server import SipLampServer


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Dynamic MX-ONE uaCSTA trunk proxy driven by SIP phone call-info subscriptions"
    )
    parser.add_argument("host", help="MX-ONE CSTA server hostname or IP")
    parser.add_argument("--port", type=int, default=8882)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--sip-listen-ip", default="0.0.0.0")
    parser.add_argument("--sip-port", type=int, default=5060)
    parser.add_argument(
        "--sip-server-ip",
        help="IP address phones should see in SIP Via headers; defaults to auto-detect",
    )
    parser.add_argument(
        "--no-capabilities",
        action="store_true",
        help="skip GetSwitchingFunctionCaps during each trunk startup",
    )
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="request SnapshotDevice after each MonitorStart",
    )
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    stop = False

    def request_stop(_signum, _frame) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    phones = CompositePhoneManager()
    monitor_manager = DynamicTrunkMonitorManager(
        DynamicTrunkMonitorConfig(
            host=args.host,
            port=args.port,
            timeout=args.timeout,
            request_capabilities=not args.no_capabilities,
            snapshot_after_monitor=args.snapshot,
        ),
        phones,
    )
    sip_lamp = SipLampServer(
        listen_ip=args.sip_listen_ip,
        listen_port=args.sip_port,
        server_ip=args.sip_server_ip,
        on_trunk_subscribed=monitor_manager.ensure_trunk,
    )
    phones.add_manager(sip_lamp)
    sip_lamp.start()
    log = logging.getLogger(__name__)
    log.info(
        "dynamic trunk proxy ready; phones should REGISTER/SUBSCRIBE as <trunk-id>@%s",
        args.sip_server_ip or sip_lamp.server_ip,
    )
    try:
        while not stop:
            time.sleep(1.0)
    finally:
        sip_lamp.close()
        log.info("stopped dynamic trunk proxy")


if __name__ == "__main__":
    main()
