from __future__ import annotations

import argparse
import logging
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from csta.csta_client import CstaClient, SentPacket
from csta.csta_packet import hex_dump
from csta.csta_parser import ParsedMessage, message_summary, parse_packet, parse_xml, pretty_xml
from csta.csta_resolver import DeviceResolution


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto-detect and monitor an MX-ONE CSTA device")
    parser.add_argument("host", help="MX-ONE server hostname or IP")
    parser.add_argument("--port", type=int, default=8882)
    parser.add_argument("--device", required=True, help="extension, group, terminal, or trunk id")
    parser.add_argument("--first-invoke-id", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    log = logging.getLogger(__name__)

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
            print_outgoing(sent)
            parsed = receive_and_print(client)
            if parsed.name == "CSTAErrorCode":
                log.warning("startup request returned CSTAErrorCode: %s", parsed.fields.get("operation"))

        resolution = client.resolve_device(args.device)
        print_resolution(resolution)

        sent_packets = client.monitor_resolved_device(resolution)
        for sent in sent_packets:
            print_outgoing(sent)

        for _sent in sent_packets:
            parsed = receive_and_print(client)
            if parsed.name == "CSTAErrorCode":
                log.error("MonitorStart failed: %s", parsed.fields.get("operation"))

        while True:
            try:
                receive_and_print(client)
            except (TimeoutError, socket.timeout):
                log.debug(
                    "no uaCSTA event received within %.1f seconds; still listening",
                    args.timeout,
                )
    finally:
        client.disconnect()


def receive_and_print(client: CstaClient) -> ParsedMessage:
    packet = client.receive_packet()
    parsed = parse_packet(packet)
    print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)
    if parsed.is_event:
        client.events.dispatch(parsed)
    return parsed


def print_resolution(resolution: DeviceResolution) -> None:
    print("\n=== DEVICE RESOLUTION ===")
    print(f"requested_id={resolution.requested_id}")
    print(f"kind={resolution.kind}")
    print(f"typeOfDevice={resolution.type_of_device}")
    print(f"cstaSubTypeOfDevice={resolution.csta_sub_type}")
    print(f"deviceCategory={resolution.device_category}")
    print(f"namedDeviceTypes={resolution.named_device_types}")
    print(f"monitor_ids={','.join(resolution.monitor_ids)}")
    if resolution.physical_devices:
        print("physical_devices=" + ",".join(device.device_id for device in resolution.physical_devices))


def print_outgoing(sent: SentPacket) -> None:
    print(f"\n>>> OUT invoke={sent.invoke_id} length={len(sent.raw)}")
    print(sent.xml)
    print(hex_dump(sent.raw))


def print_incoming(invoke_id: str, raw: bytes, name: str, xml: str) -> None:
    parsed = parse_xml(xml, invoke_id)
    print(f"\n<<< IN invoke={invoke_id} length={len(raw)} response={name}")
    print("SUMMARY " + message_summary(parsed))
    print(pretty_xml(xml))
    print(hex_dump(raw))


if __name__ == "__main__":
    main()
