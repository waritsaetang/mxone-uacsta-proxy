from __future__ import annotations

import string
from dataclasses import dataclass


class CstaPacketError(ValueError):
    """Raised when a uaCSTA packet cannot be decoded."""


@dataclass(frozen=True)
class CstaPacket:
    invoke_id: str
    xml: str
    length: int
    raw: bytes


def encode(invoke_id: str, xml: str) -> bytes:
    """Encode one captured uaCSTA packet.

    The four-byte big-endian length includes the length field itself.
    """
    if len(invoke_id) != 4 or any(ch not in string.digits for ch in invoke_id):
        raise CstaPacketError(f"invoke_id must be four ASCII digits: {invoke_id!r}")
    body = invoke_id.encode("ascii") + xml.encode("utf-8")
    packet_length = len(body) + 4
    return packet_length.to_bytes(4, "big") + body


def decode(data: bytes) -> CstaPacket:
    """Decode exactly one complete uaCSTA packet."""
    if len(data) < 8:
        raise CstaPacketError("packet is shorter than length + invoke id")
    packet_length = int.from_bytes(data[:4], "big")
    if packet_length != len(data):
        raise CstaPacketError(
            f"packet length mismatch: header={packet_length} actual={len(data)}"
        )
    invoke_id = data[4:8].decode("ascii")
    if len(invoke_id) != 4 or not invoke_id.isdigit():
        raise CstaPacketError(f"invalid invoke id: {invoke_id!r}")
    xml = data[8:].decode("utf-8")
    return CstaPacket(invoke_id=invoke_id, xml=xml, length=packet_length, raw=data)


def hex_dump(data: bytes, width: int = 16) -> str:
    """Return a tcpdump-style hex dump."""
    lines: list[str] = []
    for offset in range(0, len(data), width):
        chunk = data[offset : offset + width]
        hex_part = " ".join(f"{byte:02x}" for byte in chunk)
        ascii_part = "".join(chr(byte) if 32 <= byte < 127 else "." for byte in chunk)
        lines.append(f"{offset:04x}  {hex_part:<{width * 3}} {ascii_part}")
    return "\n".join(lines)
