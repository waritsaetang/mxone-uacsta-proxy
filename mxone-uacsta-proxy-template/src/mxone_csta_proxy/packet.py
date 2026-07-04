"""CSTA packet encoder/decoder for MX-ONE."""
from dataclasses import dataclass

@dataclass
class CstaPacket:
    invoke_id: str
    xml: str
    raw: bytes

def encode_packet(invoke_id: int | str, xml: str) -> bytes:
    if isinstance(invoke_id, int):
        invoke_text = f"{invoke_id:04d}"
    else:
        invoke_text = invoke_id
    if len(invoke_text) != 4:
        raise ValueError("InvokeID must be 4 ASCII digits")
    body = invoke_text.encode("utf-8") + xml.encode("utf-8")
    return (len(body) + 4).to_bytes(4, "big") + body

def decode_packet(raw: bytes) -> CstaPacket:
    if len(raw) < 8:
        raise ValueError("packet too short")
    total_length = int.from_bytes(raw[:4], "big")
    if total_length != len(raw):
        raise ValueError(f"length mismatch: header={total_length} actual={len(raw)}")
    body = raw[4:]
    return CstaPacket(
        invoke_id=body[:4].decode("utf-8", errors="replace"),
        xml=body[4:].decode("utf-8", errors="replace"),
        raw=raw,
    )

def hex_dump(data: bytes, width: int = 16) -> str:
    lines = []
    for offset in range(0, len(data), width):
        chunk = data[offset:offset + width]
        hex_part = " ".join(f"{b:02x}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b <= 126 else "." for b in chunk)
        lines.append(f"{offset:08x}  {hex_part:<{width*3}}  {ascii_part}")
    return "\n".join(lines)
