from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from .csta_packet import CstaPacketError, decode
from .csta_parser import root_name

LOGGER = logging.getLogger(__name__)


class UaCstaProxyError(RuntimeError):
    """Raised when the proxy cannot process a uaCSTA stream."""


@dataclass(frozen=True)
class ProxyConfig:
    upstream_host: str
    upstream_port: int = 8882
    listen_host: str = "127.0.0.1"
    listen_port: int = 8882
    max_packet_length: int = 1024 * 1024


@dataclass(frozen=True)
class PacketTrace:
    direction: str
    peer: str
    invoke_id: str
    message_name: str
    length: int


class UaCstaProxy:
    """Transparent TCP proxy for MX-ONE uaCSTA XML sessions.

    The proxy preserves the MX-ONE packet framing exactly:
    four-byte big-endian packet length, four ASCII invoke-id bytes, then XML.
    """

    def __init__(self, config: ProxyConfig) -> None:
        self.config = config
        self._server: asyncio.AbstractServer | None = None

    async def serve_forever(self) -> None:
        self._server = await asyncio.start_server(
            self._handle_client,
            self.config.listen_host,
            self.config.listen_port,
        )
        addresses = ", ".join(str(sock.getsockname()) for sock in self._server.sockets or [])
        LOGGER.info(
            "uaCSTA proxy listening on %s and forwarding to %s:%s",
            addresses,
            self.config.upstream_host,
            self.config.upstream_port,
        )
        async with self._server:
            await self._server.serve_forever()

    async def close(self) -> None:
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()
        self._server = None

    async def _handle_client(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        peer = _peer_name(client_writer)
        LOGGER.info("accepted uaCSTA client %s", peer)
        try:
            upstream_reader, upstream_writer = await asyncio.open_connection(
                self.config.upstream_host,
                self.config.upstream_port,
            )
        except Exception:
            LOGGER.exception(
                "failed to connect client %s to upstream %s:%s",
                peer,
                self.config.upstream_host,
                self.config.upstream_port,
            )
            client_writer.close()
            await client_writer.wait_closed()
            return

        tasks = (
            asyncio.create_task(
                self._relay(
                    client_reader,
                    upstream_writer,
                    direction="client->mxone",
                    peer=peer,
                )
            ),
            asyncio.create_task(
                self._relay(
                    upstream_reader,
                    client_writer,
                    direction="mxone->client",
                    peer=peer,
                )
            ),
        )
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            exc = task.exception()
            if exc is not None:
                LOGGER.debug("relay for %s stopped with %s", peer, exc)
        _close_writer(client_writer)
        _close_writer(upstream_writer)
        await asyncio.gather(
            client_writer.wait_closed(),
            upstream_writer.wait_closed(),
            return_exceptions=True,
        )
        LOGGER.info("closed uaCSTA client %s", peer)

    async def _relay(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        direction: str,
        peer: str,
    ) -> None:
        while True:
            packet = await read_packet(reader, self.config.max_packet_length)
            if packet is None:
                return
            trace = trace_packet(packet, direction=direction, peer=peer)
            LOGGER.info(
                "%s peer=%s invoke=%s message=%s length=%s",
                trace.direction,
                trace.peer,
                trace.invoke_id,
                trace.message_name,
                trace.length,
            )
            writer.write(packet)
            await writer.drain()


async def read_packet(
    reader: asyncio.StreamReader,
    max_packet_length: int = 1024 * 1024,
) -> bytes | None:
    """Read one complete uaCSTA packet from an asyncio stream.

    Returns ``None`` only when the stream closes cleanly before a new packet
    starts. Mid-packet EOF and invalid lengths are treated as protocol errors.
    """
    try:
        header = await reader.readexactly(4)
    except asyncio.IncompleteReadError as exc:
        if exc.partial:
            raise UaCstaProxyError("stream closed during uaCSTA packet header") from exc
        return None
    packet_length = int.from_bytes(header, "big")
    if packet_length < 8:
        raise UaCstaProxyError(f"invalid uaCSTA packet length {packet_length}")
    if packet_length > max_packet_length:
        raise UaCstaProxyError(
            f"uaCSTA packet length {packet_length} exceeds limit {max_packet_length}"
        )
    try:
        body = await reader.readexactly(packet_length - 4)
    except asyncio.IncompleteReadError as exc:
        raise UaCstaProxyError("stream closed during uaCSTA packet body") from exc
    return header + body


def trace_packet(packet: bytes, *, direction: str, peer: str) -> PacketTrace:
    try:
        decoded = decode(packet)
        invoke_id = decoded.invoke_id
        message_name = root_name(decoded.xml) or "unknown"
    except (CstaPacketError, UnicodeDecodeError):
        invoke_id = "????"
        message_name = "unparseable"
    return PacketTrace(
        direction=direction,
        peer=peer,
        invoke_id=invoke_id,
        message_name=message_name,
        length=len(packet),
    )


def _peer_name(writer: asyncio.StreamWriter) -> str:
    peer = writer.get_extra_info("peername")
    if isinstance(peer, tuple):
        return ":".join(str(part) for part in peer[:2])
    return str(peer)


def _close_writer(writer: asyncio.StreamWriter) -> None:
    if not writer.is_closing():
        writer.close()
