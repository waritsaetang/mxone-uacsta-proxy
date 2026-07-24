from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from csta.phone_manager import CompositePhoneManager, PhoneManager, load_phone_endpoints
from csta.sip_lamp_server import SipLampServer
from csta.trunk_monitor_service import TrunkMonitorConfig, TrunkMonitorService


def main() -> None:
    parser = argparse.ArgumentParser(
        description="MX-ONE uaCSTA trunk state proxy for Mitel 6900 phone endpoints"
    )
    parser.add_argument("host", help="MX-ONE CSTA server hostname or IP")
    parser.add_argument("--port", type=int, default=8882)
    parser.add_argument("--trunk-id", required=True, help="MX-ONE trunk device number")
    parser.add_argument(
        "--phones",
        help="JSON file with a 'phones' list of endpoint objects",
    )
    parser.add_argument(
        "--sip-lamp",
        action="store_true",
        help="enable UDP SIP call-info lamp server for Mitel 6900 phones",
    )
    parser.add_argument("--sip-listen-ip", default="0.0.0.0")
    parser.add_argument("--sip-port", type=int, default=5060)
    parser.add_argument(
        "--sip-server-ip",
        help="IP address phones should see in SIP Via headers; defaults to auto-detect",
    )
    parser.add_argument("--first-invoke-id", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument(
        "--no-capabilities",
        action="store_true",
        help="skip GetSwitchingFunctionCaps during startup",
    )
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="request SnapshotDevice after MonitorStart",
    )
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    managers = []
    if args.phones:
        managers.append(PhoneManager(load_phone_endpoints(args.phones)))
    sip_lamp = None
    if args.sip_lamp:
        sip_lamp = SipLampServer(
            listen_ip=args.sip_listen_ip,
            listen_port=args.sip_port,
            server_ip=args.sip_server_ip,
        )
        sip_lamp.start()
        managers.append(sip_lamp)
    phones = CompositePhoneManager(managers)
    config = TrunkMonitorConfig(
        host=args.host,
        port=args.port,
        trunk_id=args.trunk_id,
        first_invoke_id=args.first_invoke_id,
        timeout=args.timeout,
        request_capabilities=not args.no_capabilities,
        snapshot_after_monitor=args.snapshot,
    )
    service = TrunkMonitorService(config, phones)
    try:
        service.run_forever()
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("stopping trunk proxy")
    finally:
        if sip_lamp is not None:
            sip_lamp.close()


if __name__ == "__main__":
    main()
