from __future__ import annotations

import logging
import socket
import threading
import time
from dataclasses import dataclass
from collections.abc import Callable

from .phone_manager import PhoneDeliveryResult, PhoneEndpoint
from .trunk_state import TrunkSnapshot

LOGGER = logging.getLogger(__name__)
TrunkSubscriptionCallback = Callable[[str], None]


@dataclass
class SipDialog:
    phone_ip: str
    phone_port: int
    server_ip: str
    from_header: str
    to_header: str
    call_id: str
    user: str
    appearance_index: int
    transport: str = "udp"
    cseq: int = 1
    expires_at: float = 0.0
    expires_seconds: int = 86400


class SipLampServer:
    """Minimal SIP call-info server for Mitel 6900 lamp control.

    Phones REGISTER/SUBSCRIBE to this server. Trunk state updates are sent as
    NOTIFY messages with ``appearance-state=seized`` or ``appearance-state=idle``.
    """

    def __init__(
        self,
        listen_ip: str = "0.0.0.0",
        listen_port: int = 5060,
        server_ip: str | None = None,
        on_trunk_subscribed: TrunkSubscriptionCallback | None = None,
    ) -> None:
        self.listen_ip = listen_ip
        self.listen_port = listen_port
        self.server_ip = server_ip or _default_server_ip()
        self.dialogs: dict[str, SipDialog] = {}
        self.on_trunk_subscribed = on_trunk_subscribed
        self._appearance_by_phone_trunk: dict[tuple[str, str], int] = {}
        self._next_appearance_by_phone: dict[str, int] = {}
        self._lock = threading.RLock()
        self._udp_sock: socket.socket | None = None
        self._tcp_sock: socket.socket | None = None
        self._udp_thread: threading.Thread | None = None
        self._tcp_thread: threading.Thread | None = None
        self._refresh_thread: threading.Thread | None = None
        self._stopped = threading.Event()
        self._last_lamp_state_by_trunk: dict[str, str] = {}
        self.registration_expires_seconds = 600
        self.subscription_expires_seconds = 300
        self.refresh_interval_seconds = 60.0

    def start(self) -> None:
        if self._udp_sock is not None or self._tcp_sock is not None:
            return
        udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_sock.bind((self.listen_ip, self.listen_port))
        udp_sock.settimeout(1.0)
        self._udp_sock = udp_sock
        self._udp_thread = threading.Thread(target=self._serve_udp, daemon=True)
        self._udp_thread.start()
        LOGGER.info("SIP lamp server listening on UDP %s:%s", self.listen_ip, self.listen_port)

        tcp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        tcp_sock.bind((self.listen_ip, self.listen_port))
        tcp_sock.listen()
        tcp_sock.settimeout(1.0)
        self._tcp_sock = tcp_sock
        self._tcp_thread = threading.Thread(target=self._serve_tcp, daemon=True)
        self._tcp_thread.start()
        LOGGER.info("SIP lamp server listening on TCP %s:%s", self.listen_ip, self.listen_port)
        self._refresh_thread = threading.Thread(target=self._refresh_loop, daemon=True)
        self._refresh_thread.start()

    def close(self) -> None:
        self._stopped.set()
        udp_sock = self._udp_sock
        tcp_sock = self._tcp_sock
        self._udp_sock = None
        self._tcp_sock = None
        if udp_sock is not None:
            udp_sock.close()
        if tcp_sock is not None:
            tcp_sock.close()

    def broadcast(self, snapshot: TrunkSnapshot) -> list[PhoneDeliveryResult]:
        lamp_state = _lamp_state(snapshot)
        with self._lock:
            if lamp_state == self._last_lamp_state_by_trunk.get(snapshot.trunk_id):
                return []
            self._last_lamp_state_by_trunk[snapshot.trunk_id] = lamp_state
        results = self.notify_trunk(snapshot.trunk_id, lamp_state)
        if results and not any(result.ok for result in results):
            with self._lock:
                self._last_lamp_state_by_trunk.pop(snapshot.trunk_id, None)
        return results

    def notify_all(self, lamp_state: str) -> list[PhoneDeliveryResult]:
        if lamp_state not in {"idle", "seized"}:
            raise ValueError(f"unsupported lamp state: {lamp_state}")
        results: list[PhoneDeliveryResult] = []
        self._prune_expired_dialogs()
        with self._lock:
            dialogs = list(self.dialogs.items())
        for key, dialog in dialogs:
            result = self._notify(dialog, lamp_state)
            results.append(result)
            if result.ok:
                dialog.cseq += 1
            else:
                LOGGER.warning("failed to NOTIFY SIP dialog %s: %s", key, result.error)
        if not results:
            LOGGER.info("no SIP call-info SUBSCRIBE dialog yet; lamp state=%s held", lamp_state)
        return results

    def notify_trunk(self, trunk_id: str, lamp_state: str) -> list[PhoneDeliveryResult]:
        if lamp_state not in {"idle", "seized"}:
            raise ValueError(f"unsupported lamp state: {lamp_state}")
        results: list[PhoneDeliveryResult] = []
        self._prune_expired_dialogs()
        with self._lock:
            dialogs = list(self.dialogs.items())
        for key, dialog in dialogs:
            if dialog.user != trunk_id:
                continue
            result = self._notify(dialog, lamp_state)
            results.append(result)
            if result.ok:
                dialog.cseq += 1
            else:
                LOGGER.warning("failed to NOTIFY SIP dialog %s: %s", key, result.error)
        if not results:
            LOGGER.info("no SIP call-info SUBSCRIBE dialog for trunk=%s; lamp state=%s held", trunk_id, lamp_state)
        return results

    def _serve_udp(self) -> None:
        assert self._udp_sock is not None
        while not self._stopped.is_set():
            try:
                data, addr = self._udp_sock.recvfrom(8192)
            except socket.timeout:
                continue
            except OSError:
                return
            message = data.decode(errors="ignore")
            LOGGER.debug("SIP UDP from %s:%s\n%s", addr[0], addr[1], message)
            self._handle_message(message, addr, "udp")

    def _serve_tcp(self) -> None:
        assert self._tcp_sock is not None
        while not self._stopped.is_set():
            try:
                conn, addr = self._tcp_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(
                target=self._handle_tcp_connection,
                args=(conn, addr),
                daemon=True,
            ).start()

    def _handle_tcp_connection(self, conn: socket.socket, addr: tuple[str, int]) -> None:
        with conn:
            conn.settimeout(5.0)
            try:
                data = conn.recv(65535)
            except OSError:
                return
            if not data:
                return
            message = data.decode(errors="ignore")
            LOGGER.debug("SIP TCP from %s:%s\n%s", addr[0], addr[1], message)
            self._handle_message(message, addr, "tcp", conn)

    def _handle_message(
        self,
        message: str,
        addr: tuple[str, int],
        transport: str,
        conn: socket.socket | None = None,
    ) -> None:
        if message.startswith("REGISTER"):
            self._handle_register(message, addr, transport, conn)
        elif message.startswith("SUBSCRIBE"):
            self._handle_subscribe(message, addr, transport, conn)

    def _handle_register(
        self,
        message: str,
        addr: tuple[str, int],
        transport: str,
        conn: socket.socket | None = None,
    ) -> None:
        to_header = get_header_value(message, "To")
        call_id = get_header_value(message, "Call-ID")
        user, host = _user_host_from_header(to_header)
        tagged_to_header = _replace_or_add_tag(to_header, _dialog_tag(user, call_id))
        expires_seconds = _subscription_expires(
            message,
            default=self.registration_expires_seconds,
            maximum=self.registration_expires_seconds,
        )
        contact_header = _contact_header_with_expires(get_header(message, "Contact"), expires_seconds)
        response = (
            "SIP/2.0 200 OK\r\n"
            f"{get_header(message, 'Via')}\r\n"
            f"{get_header(message, 'From')}\r\n"
            f"To: {tagged_to_header}\r\n"
            f"{get_header(message, 'Call-ID')}\r\n"
            f"{get_header(message, 'CSeq')}\r\n"
            f"{contact_header}\r\n"
            f"Expires: {expires_seconds}\r\n"
            "Server: MX-ONE\r\n"
            "Allow: INVITE, ACK, CANCEL, BYE, NOTIFY, REFER, OPTIONS, UPDATE, PRACK, SUBSCRIBE, INFO, PUBLISH\r\n"
            "Allow-Events: message-summary, call-info\r\n"
            "Content-Length: 0\r\n"
            "\r\n"
        )
        self._send_response(response, addr, transport, conn)
        LOGGER.info(
            "SIP REGISTER OK via %s for %s:%s trunk=%s host=%s expires=%s",
            transport.upper(),
            addr[0],
            addr[1],
            user,
            host,
            expires_seconds,
        )
        if host and self.server_ip and host.split(":", 1)[0] != self.server_ip:
            LOGGER.warning(
                "SIP REGISTER host %s does not match configured sip-server-ip %s for trunk=%s",
                host,
                self.server_ip,
                user,
            )
        # REGISTER alone is not enough to identify a monitored trunk. Some
        # Mitel phones REGISTER transient line identifiers such as 49381/49382.
        # Only SUBSCRIBE call-info should start an MX-ONE monitor.

    def _handle_subscribe(
        self,
        message: str,
        addr: tuple[str, int],
        transport: str,
        conn: socket.socket | None = None,
    ) -> None:
        call_id = get_header_value(message, "Call-ID")
        event = get_header_value(message, "Event")
        to_header = get_header_value(message, "To")
        user = _user_from_to_header(to_header)
        local_tag = _dialog_tag(user, call_id)
        tagged_to_header = _replace_or_add_tag(to_header, local_tag)
        key = f"{addr[0]}:{user}:{call_id}"
        is_call_info = event.split(";", 1)[0].strip().lower() == "call-info"
        expires_seconds = _subscription_expires(
            message,
            default=self.subscription_expires_seconds,
            maximum=self.subscription_expires_seconds,
        )
        recovered_in_dialog = False
        if is_call_info:
            with self._lock:
                existing_dialog = self.dialogs.get(key)
            if existing_dialog is None and _header_has_tag(to_header):
                recovered_in_dialog = True
                LOGGER.warning(
                    "recovering unknown in-dialog SIP SUBSCRIBE after restart key=%s from %s:%s",
                    key,
                    addr[0],
                    addr[1],
                )
            if expires_seconds == 0:
                with self._lock:
                    self.dialogs.pop(key, None)
                response = (
                    "SIP/2.0 202 Accepted\r\n"
                    f"{get_header(message, 'Via')}\r\n"
                    f"{get_header(message, 'From')}\r\n"
                    f"To: {tagged_to_header}\r\n"
                    f"Call-ID: {call_id}\r\n"
                    f"{get_header(message, 'CSeq')}\r\n"
                    "Expires: 0\r\n"
                    "Content-Length: 0\r\n"
                    "\r\n"
                )
                self._send_response(response, addr, transport, conn)
                LOGGER.info("removed SIP call-info dialog %s by SUBSCRIBE expires=0", key)
                return
        response = (
            "SIP/2.0 202 Accepted\r\n"
            f"{get_header(message, 'Via')}\r\n"
            f"{get_header(message, 'From')}\r\n"
            f"To: {tagged_to_header}\r\n"
            f"Call-ID: {call_id}\r\n"
            f"{get_header(message, 'CSeq')}\r\n"
            f"Expires: {expires_seconds}\r\n"
            "Content-Length: 0\r\n"
            "\r\n"
        )
        self._send_response(response, addr, transport, conn)
        LOGGER.info("SIP SUBSCRIBE %s via %s from %s:%s", event, transport.upper(), addr[0], addr[1])
        if not is_call_info:
            return

        phone_ip, phone_port = _contact_addr(message, addr)
        with self._lock:
            existing_dialog = self.dialogs.get(key)
            if existing_dialog is not None:
                next_cseq = existing_dialog.cseq
            elif recovered_in_dialog:
                next_cseq = _recovered_notify_cseq(message)
            else:
                next_cseq = 1
            self.dialogs[key] = SipDialog(
                phone_ip=phone_ip,
                phone_port=phone_port,
                server_ip=self.server_ip,
                from_header=get_header_value(message, "From"),
                to_header=tagged_to_header,
                call_id=call_id,
                user=user,
                appearance_index=self._appearance_index(phone_ip, user),
                transport=transport,
                cseq=next_cseq,
                expires_at=time.time() + expires_seconds,
                expires_seconds=expires_seconds,
            )
        LOGGER.info(
            "stored SIP call-info dialog %s trunk=%s phone=%s:%s appearance=%s",
            key,
            user,
            phone_ip,
            phone_port,
            self.dialogs[key].appearance_index,
        )
        if self.on_trunk_subscribed is not None and user:
            self.on_trunk_subscribed(user)
        with self._lock:
            last_state = self._last_lamp_state_by_trunk.setdefault(user, "idle")
            dialog = self.dialogs[key]
        result = self._notify(dialog, last_state)
        if result.ok:
            with self._lock:
                dialog.cseq += 1

    def _notify(self, dialog: SipDialog, lamp_state: str) -> PhoneDeliveryResult:
        notify = (
            f"NOTIFY sip:{dialog.user}@{dialog.phone_ip}:{dialog.phone_port} SIP/2.0\r\n"
            f"Via: SIP/2.0/{dialog.transport.upper()} {dialog.server_ip}:{self.listen_port};branch=z9hG4bK{dialog.user}{dialog.cseq}\r\n"
            "Max-Forwards: 70\r\n"
            f"From: {dialog.to_header}\r\n"
            f"To: {dialog.from_header}\r\n"
            f"Call-ID: {dialog.call_id}\r\n"
            f"CSeq: {dialog.cseq} NOTIFY\r\n"
            "Event: call-info\r\n"
            f"Subscription-State: active;expires={_remaining_expires(dialog)}\r\n"
            f"Call-Info: <sip:test>;appearance-index=*;appearance-state={lamp_state}\r\n"
            "Content-Length: 0\r\n"
            "\r\n"
        )
        endpoint = PhoneEndpoint(
            name=f"sip:{dialog.user}@{dialog.phone_ip}",
            url=f"sip:{dialog.user}@{dialog.phone_ip}:{dialog.phone_port}",
            method="NOTIFY",
        )
        try:
            self._send_notify(notify, (dialog.phone_ip, dialog.phone_port), dialog.transport)
        except OSError as exc:
            return PhoneDeliveryResult(endpoint, ok=False, error=str(exc))
        LOGGER.info("SIP NOTIFY %s sent via %s to %s", lamp_state, dialog.transport.upper(), endpoint.name)
        return PhoneDeliveryResult(endpoint, ok=True)

    def _appearance_index(self, phone_ip: str, trunk_id: str) -> int:
        key = (phone_ip, trunk_id)
        if key in self._appearance_by_phone_trunk:
            return self._appearance_by_phone_trunk[key]
        next_index = self._next_appearance_by_phone.get(phone_ip, 1)
        self._appearance_by_phone_trunk[key] = next_index
        self._next_appearance_by_phone[phone_ip] = next_index + 1
        return next_index

    def _send_response(
        self,
        message: str,
        addr: tuple[str, int],
        transport: str,
        conn: socket.socket | None = None,
    ) -> None:
        if transport == "tcp":
            if conn is None:
                raise RuntimeError("TCP response requires an active connection")
            conn.sendall(message.encode())
            return
        self._send_udp(message, addr)

    def _send_notify(self, message: str, addr: tuple[str, int], transport: str) -> None:
        if transport == "tcp":
            with socket.create_connection(addr, timeout=3.0) as conn:
                conn.sendall(message.encode())
            return
        self._send_udp(message, addr)

    def _send_udp(self, message: str, addr: tuple[str, int]) -> None:
        if self._udp_sock is None:
            raise RuntimeError("SIP lamp server UDP socket is not started")
        self._udp_sock.sendto(message.encode(), addr)

    def _refresh_loop(self) -> None:
        while not self._stopped.wait(self.refresh_interval_seconds):
            self.refresh_lamps()

    def refresh_lamps(self) -> None:
        self._prune_expired_dialogs()
        with self._lock:
            states = dict(self._last_lamp_state_by_trunk)
        for trunk_id, lamp_state in states.items():
            self.notify_trunk(trunk_id, lamp_state)

    def _prune_expired_dialogs(self) -> None:
        now = time.time()
        with self._lock:
            expired = [
                key
                for key, dialog in self.dialogs.items()
                if dialog.expires_at and dialog.expires_at <= now
            ]
            for key in expired:
                self.dialogs.pop(key, None)
        for key in expired:
            LOGGER.info("expired SIP call-info dialog %s", key)


def get_header(message: str, name: str) -> str:
    for line in message.split("\r\n"):
        if line.lower().startswith(name.lower() + ":"):
            return line
    return ""


def get_header_value(message: str, name: str) -> str:
    header = get_header(message, name)
    if ":" in header:
        return header.split(":", 1)[1].strip()
    return ""


def _lamp_state(snapshot: TrunkSnapshot) -> str:
    if snapshot.active_call_count > 0 or snapshot.status in {"busy", "failed"}:
        return "seized"
    return "idle"


def _user_from_to_header(to_header: str) -> str:
    user, _host = _user_host_from_header(to_header)
    return user


def _user_host_from_header(header_value: str) -> tuple[str, str]:
    if "sip:" not in header_value:
        return "", ""
    uri = header_value.split("sip:", 1)[1]
    uri = uri.split(">", 1)[0].split(";", 1)[0]
    if "@" not in uri:
        return uri, ""
    user, host = uri.split("@", 1)
    return user, host


def _contact_addr(message: str, fallback_addr: tuple[str, int]) -> tuple[str, int]:
    contact = get_header_value(message, "Contact")
    _user, host = _user_host_from_header(contact)
    if not host:
        return fallback_addr[0], 5060
    host = host.split(";", 1)[0].strip()
    if host.startswith("[") and "]" in host:
        end = host.find("]")
        ip = host[1:end]
        remainder = host[end + 1 :]
        if remainder.startswith(":"):
            return ip, _safe_port(remainder[1:], 5060)
        return ip, 5060
    if ":" in host:
        ip, port = host.rsplit(":", 1)
        return ip, _safe_port(port, 5060)
    return host, 5060


def _safe_port(value: str, default: int) -> int:
    try:
        port = int(value)
    except ValueError:
        return default
    if 1 <= port <= 65535:
        return port
    return default


def _subscription_expires(message: str, default: int, maximum: int) -> int:
    header_value = get_header_value(message, "Expires")
    if not header_value:
        contact = get_header_value(message, "Contact")
        for part in contact.split(";")[1:]:
            name, separator, value = part.strip().partition("=")
            if separator and name.lower() == "expires":
                header_value = value
                break
    if not header_value:
        return default
    try:
        expires = int(header_value)
    except ValueError:
        return default
    if expires <= 0:
        return 0
    return min(expires, maximum)


def _remaining_expires(dialog: SipDialog) -> int:
    if not dialog.expires_at:
        return dialog.expires_seconds
    return max(0, int(dialog.expires_at - time.time()))


def _recovered_notify_cseq(message: str) -> int:
    cseq_header = get_header_value(message, "CSeq")
    first_token = cseq_header.split(maxsplit=1)[0] if cseq_header else ""
    try:
        cseq = int(first_token)
    except ValueError:
        return 1
    if cseq < 1:
        return 1
    return min(cseq, 2_147_483_646)


def _contact_header_with_expires(contact_header: str, expires: int) -> str:
    if not contact_header:
        return f"Contact: *;expires={expires}"
    name, separator, value = contact_header.partition(":")
    if not separator:
        return contact_header
    parts = [part for part in value.strip().split(";") if not part.strip().lower().startswith("expires=")]
    return f"{name}: {';'.join(parts)};expires={expires}"


def _replace_or_add_tag(header_value: str, tag: str) -> str:
    parts = [part for part in header_value.split(";") if not part.strip().lower().startswith("tag=")]
    return ";".join(parts) + f";tag={tag}"


def _header_has_tag(header_value: str) -> bool:
    return any(part.strip().lower().startswith("tag=") for part in header_value.split(";")[1:])


def _dialog_tag(user: str, call_id: str) -> str:
    safe = "".join(ch if ch.isalnum() else "" for ch in f"{user}{call_id}")
    return f"py{subsafe(safe)}"


def subsafe(value: str) -> str:
    return value[:24] or "sub"


def _default_server_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            return str(probe.getsockname()[0])
    except OSError:
        return "127.0.0.1"
