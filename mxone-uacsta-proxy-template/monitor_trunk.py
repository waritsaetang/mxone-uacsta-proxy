from __future__ import annotations

import argparse
import logging
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from csta.csta_client import CstaClient
from csta.csta_packet import hex_dump
from csta.csta_parser import message_summary, parse_packet, parse_xml, pretty_xml


def main() -> None:
    parser = argparse.ArgumentParser(description="Mitel MX-ONE uaCSTA trunk monitor")
    parser.add_argument("host", help="MX-ONE server hostname or IP")
    parser.add_argument("--port", type=int, default=8882)
    parser.add_argument("--trunk-id", required=True, help="10 digit route/server/trunk line identity")
    parser.add_argument("--first-invoke-id", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument(
        "--snapshot",
        action="store_true",
        help="request SnapshotDevice once after MonitorStart",
    )
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    log = logging.getLogger(__name__)
    log.info("monitoring trunk id %s", args.trunk_id)

    client = CstaClient(
        args.host,
        port=args.port,
        timeout=args.timeout,
        first_invoke_id=args.first_invoke_id,
    )
    client.connect()
    try:
        for sender in (
            client.system_register,
            client.request_system_status,
            client.request_system_status,
            client.get_switching_caps,
        ):
            sent = sender()
            print_outgoing(sent.invoke_id, sent.raw, sent.xml)
            packet = client.receive_packet()
            parsed = parse_packet(packet)
            print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)

        sent = client.monitor_start_device_number(args.trunk_id)
        print_outgoing(sent.invoke_id, sent.raw, sent.xml)
        packet = client.receive_packet()
        parsed = parse_packet(packet)
        print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)
        if parsed.name == "CSTAErrorCode":
            log.error("MonitorStart failed: %s", parsed.fields.get("operation"))
            return

        if args.snapshot:
            sent = client.snapshot_device_number(args.trunk_id)
            print_outgoing(sent.invoke_id, sent.raw, sent.xml)
            packet = client.receive_packet()
            parsed = parse_packet(packet)
            print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)

        while True:
            try:
                packet = client.receive_packet()
            except (TimeoutError, socket.timeout):
                log.debug(
                    "no uaCSTA event received within %.1f seconds; still listening",
                    args.timeout,
                )
                continue
            parsed = parse_packet(packet)
            print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)
    finally:
        client.disconnect()


def print_outgoing(invoke_id: str, raw: bytes, xml: str) -> None:
    print(f"\n>>> OUT invoke={invoke_id} length={len(raw)}")
    print(xml)
    print(hex_dump(raw))


def print_incoming(invoke_id: str, raw: bytes, name: str, xml: str) -> None:
    parsed = parse_xml(xml, invoke_id)
    print(f"\n<<< IN invoke={invoke_id} length={len(raw)} response={name}")
    print("SUMMARY " + message_summary(parsed))
    print(pretty_xml(xml))
    print(hex_dump(raw))


if __name__ == "__main__":
    main()
