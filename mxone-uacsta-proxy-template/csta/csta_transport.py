from __future__ import annotations

import logging
import socket
from dataclasses import dataclass

from . import csta_packet
from .csta_packet import CstaPacket

LOGGER = logging.getLogger(__name__)


@dataclass
class TcpConfig:
    host: str
    port: int = 8882
    timeout: float = 10.0


class CstaTransport:
    def __init__(self, host: str, port: int = 8882, timeout: float = 10.0) -> None:
        self.config = TcpConfig(host=host, port=port, timeout=timeout)
        self._socket: socket.socket | None = None

    @property
    def is_connected(self) -> bool:
        return self._socket is not None

    def connect(self) -> None:
        self.close()
        LOGGER.info("connecting to %s:%s", self.config.host, self.config.port)
        sock = socket.create_connection(
            (self.config.host, self.config.port), timeout=self.config.timeout
        )
        sock.settimeout(self.config.timeout)
        self._socket = sock

    def close(self) -> None:
        sock = self._socket
        self._socket = None
        if sock is not None:
            LOGGER.info("closing TCP connection")
            sock.close()

    def reconnect(self) -> None:
        self.connect()

    def send_packet(self, invoke_id: str, xml: str) -> bytes:
        sock = self._require_socket()
        packet = csta_packet.encode(invoke_id, xml)
        LOGGER.debug("sending invoke=%s length=%s", invoke_id, len(packet))
        sock.sendall(packet)
        return packet

    def receive_packet(self) -> CstaPacket:
        sock = self._require_socket()
        header = self._recv_exact(sock, 4)
        packet_length = int.from_bytes(header, "big")
        if packet_length < 8:
            raise csta_packet.CstaPacketError(f"invalid packet length {packet_length}")
        body = self._recv_exact(sock, packet_length - 4)
        packet = csta_packet.decode(header + body)
        LOGGER.debug("received invoke=%s length=%s", packet.invoke_id, packet.length)
        return packet

    def _require_socket(self) -> socket.socket:
        if self._socket is None:
            raise RuntimeError("transport is not connected")
        return self._socket

    @staticmethod
    def _recv_exact(sock: socket.socket, length: int) -> bytes:
        chunks = bytearray()
        while len(chunks) < length:
            chunk = sock.recv(length - len(chunks))
            if not chunk:
                raise ConnectionError("TCP connection closed while receiving packet")
            chunks.extend(chunk)
        return bytes(chunks)
