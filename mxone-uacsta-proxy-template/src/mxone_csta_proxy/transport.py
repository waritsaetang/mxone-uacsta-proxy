"""TCP transport for MX-ONE CSTA."""
import socket
from .packet import encode_packet, decode_packet, CstaPacket

class CstaTransport:
    def __init__(self, host: str, port: int = 8882, timeout: float = 10.0):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock: socket.socket | None = None

    def connect(self) -> None:
        self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)

    def close(self) -> None:
        if self.sock:
            self.sock.close()
            self.sock = None

    def recv_all(self, size: int) -> bytes:
        if not self.sock:
            raise RuntimeError("socket not connected")
        data = b""
        while len(data) < size:
            chunk = self.sock.recv(size - len(data))
            if not chunk:
                raise ConnectionError("socket closed")
            data += chunk
        return data

    def send_xml(self, invoke_id: int | str, xml: str) -> bytes:
        if not self.sock:
            raise RuntimeError("socket not connected")
        packet = encode_packet(invoke_id, xml)
        self.sock.sendall(packet)
        return packet

    def recv_packet(self) -> CstaPacket:
        hdr = self.recv_all(4)
        total_length = int.from_bytes(hdr, "big")
        body = self.recv_all(total_length - 4)
        return decode_packet(hdr + body)
