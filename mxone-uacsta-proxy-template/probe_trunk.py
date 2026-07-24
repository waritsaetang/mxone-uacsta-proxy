from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from csta.csta_client import CstaClient
from csta.csta_messages import ED4_NS, XML_DECL, XSI_NS
from csta.csta_parser import ParsedMessage, parse_packet


@dataclass(frozen=True)
class Variant:
    name: str
    value: str
    device_attrs: str


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe MX-ONE CSTA trunk DeviceID forms")
    parser.add_argument("host")
    parser.add_argument("--port", type=int, default=8882)
    parser.add_argument("--trunk-id", required=True)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    variants = [
        Variant("xsi-number", args.trunk_id, 'xsi:type="Number"'),
        Variant("type-deviceNumber", args.trunk_id, 'typeOfNumber="deviceNumber"'),
        Variant("type-dialingNumber", args.trunk_id, 'typeOfNumber="dialingNumber"'),
        Variant("plain", args.trunk_id, ""),
        Variant("tel-uri", f"tel:{args.trunk_id}", 'xsi:type="Number"'),
    ]

    for variant in variants:
        print(f"\n=== VARIANT {variant.name}: {variant.value} {variant.device_attrs} ===")
        try:
            probe_variant(args.host, args.port, args.timeout, variant)
        except Exception as exc:
            print(f"ERROR {type(exc).__name__}: {exc}")


def probe_variant(host: str, port: int, timeout: float, variant: Variant) -> None:
    client = CstaClient(host, port=port, timeout=timeout, first_invoke_id=1)
    client.connect()
    try:
        for sender in (
            client.system_register,
            client.request_system_status,
            client.get_switching_caps,
        ):
            sender()
            parsed = receive(client)
            print_result("startup", parsed)

        monitor_xml = monitor_start_xml(variant)
        sent = client.send_xml(monitor_xml)
        print(f"OUT MonitorStart invoke={sent.invoke_id} length={len(sent.raw)}")
        print(monitor_xml)
        parsed = receive(client)
        print_result("MonitorStart", parsed)

        snapshot_xml = snapshot_device_xml(variant)
        sent = client.send_xml(snapshot_xml)
        print(f"OUT SnapshotDevice invoke={sent.invoke_id} length={len(sent.raw)}")
        print(snapshot_xml)
        parsed = receive(client)
        print_result("SnapshotDevice", parsed)
    finally:
        client.disconnect()


def receive(client: CstaClient) -> ParsedMessage:
    packet = client.receive_packet()
    return parse_packet(packet)


def print_result(label: str, parsed: ParsedMessage) -> None:
    operation = parsed.fields.get("operation")
    monitor = parsed.fields.get("monitorCrossRefID")
    status = parsed.fields.get("systemStatus")
    detail = operation or monitor or status or ""
    print(f"IN {label}: {parsed.name} {detail}")


def monitor_start_xml(variant: Variant) -> str:
    attrs = f" {variant.device_attrs}" if variant.device_attrs else ""
    return (
        f'{XML_DECL}<MonitorStart xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f'<monitorObject xmlns:xsi="{XSI_NS}">'
        f"<deviceObject{attrs}>{variant.value}</deviceObject>"
        "</monitorObject></MonitorStart>"
    )


def snapshot_device_xml(variant: Variant) -> str:
    attrs = f" {variant.device_attrs}" if variant.device_attrs else ""
    return (
        f'{XML_DECL}<SnapshotDevice xmlns="{ED4_NS}" xmlns:xsi="{XSI_NS}">'
        f"<snapshotObject{attrs}>{variant.value}</snapshotObject>"
        "</SnapshotDevice>"
    )


if __name__ == "__main__":
    main()
