from __future__ import annotations

import argparse
import logging
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from csta.csta_client import CstaClient
from csta.csta_packet import hex_dump
from csta.csta_parser import parse_packet, pretty_xml


def main() -> None:
    parser = argparse.ArgumentParser(description="Mitel MX-ONE uaCSTA startup demo")
    parser.add_argument("host", help="MX-ONE server hostname or IP")
    parser.add_argument("--port", type=int, default=8882)
    parser.add_argument("--device", default="9388")
    parser.add_argument(
        "--trunk",
        action="store_true",
        help="monitor a trunk device number directly instead of extension/terminal startup",
    )
    parser.add_argument("--first-invoke-id", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    if not args.trunk and args.device.isdigit() and len(args.device) == 10:
        args.trunk = True

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if args.trunk:
        logging.getLogger(__name__).info(
            "using trunk mode for device %s", args.device
        )

    client = CstaClient(
        args.host,
        port=args.port,
        timeout=args.timeout,
        first_invoke_id=args.first_invoke_id,
    )
    client.connect()
    try:
        if args.trunk:
            run_trunk_mode(client, args)
            return

        startup_responses = []
        for sender in (
            lambda: client.get_switching_devices("00000"),
            client.system_register,
            client.request_system_status,
            client.request_system_status,
            client.get_switching_caps,
            lambda: client.get_switching_devices(args.device),
        ):
            sent = sender()
            print_outgoing(sent.invoke_id, sent.raw, sent.xml)
            packet = client.receive_packet()
            parsed = parse_packet(packet)
            startup_responses.append(parsed)
            print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)
            if parsed.name == "GetSwitchingFunctionDevicesResponse":
                while parsed.name != "SwitchingFunctionDevices":
                    packet = client.receive_packet()
                    parsed = parse_packet(packet)
                    startup_responses.append(parsed)
                    print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)

        physical_devices = [
            device.device_id
            for response in startup_responses
            if response.name == "SwitchingFunctionDevices"
            for device in response.devices
            if device.device_id.startswith("N<")
        ] or [f"N<{args.device}!4>", f"N<{args.device}!3>", f"N<{args.device}!2>"]

        for physical_device in physical_devices:
            sent = client.monitor_start(physical_device)
            print_outgoing(sent.invoke_id, sent.raw, sent.xml)
        sent = client.monitor_start(args.device, full_filter=True)
        print_outgoing(sent.invoke_id, sent.raw, sent.xml)

        while True:
            try:
                packet = client.receive_packet()
            except (TimeoutError, socket.timeout):
                logging.getLogger(__name__).debug(
                    "no uaCSTA event received within %.1f seconds; still listening",
                    args.timeout,
                )
                continue
            parsed = parse_packet(packet)
            print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)
            if parsed.is_event:
                client.events.dispatch(parsed)
    finally:
        client.disconnect()


def run_trunk_mode(client: CstaClient, args: argparse.Namespace) -> None:
    """Run the minimal startup needed to test a trunk device number."""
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

    sent = client.monitor_start(args.device)
    print_outgoing(sent.invoke_id, sent.raw, sent.xml)
    packet = client.receive_packet()
    parsed = parse_packet(packet)
    print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)

    sent = client.snapshot_device(args.device)
    print_outgoing(sent.invoke_id, sent.raw, sent.xml)
    packet = client.receive_packet()
    parsed = parse_packet(packet)
    print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)

    while True:
        try:
            packet = client.receive_packet()
        except (TimeoutError, socket.timeout):
            logging.getLogger(__name__).debug(
                "no uaCSTA event received within %.1f seconds; still listening",
                args.timeout,
            )
            continue
        parsed = parse_packet(packet)
        print_incoming(packet.invoke_id, packet.raw, parsed.name, packet.xml)
        if parsed.is_event:
            client.events.dispatch(parsed)


def print_outgoing(invoke_id: str, raw: bytes, xml: str) -> None:
    print(f"\n>>> OUT invoke={invoke_id} length={len(raw)}")
    print(xml)
    print(hex_dump(raw))


def print_incoming(invoke_id: str, raw: bytes, name: str, xml: str) -> None:
    print(f"\n<<< IN invoke={invoke_id} length={len(raw)} response={name}")
    print(pretty_xml(xml))
    print(hex_dump(raw))


if __name__ == "__main__":
    main()
