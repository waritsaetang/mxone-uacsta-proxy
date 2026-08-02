from __future__ import annotations

import logging
import math
import random
import socket
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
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
    event: str = "call-info"
    transport: str = "udp"
    cseq: int = 1
    expires_at: float = 0.0
    expires_seconds: int = 86400
    aastra_id: str = ""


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
        self.invite_prompt_seconds = 2.0
        self.line_seize_invite_prompt_enabled = True
        self.line_seize_invite_timeout_seconds = 3.0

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
            LOGGER.info("no SIP lamp SUBSCRIBE dialog yet; lamp state=%s held", lamp_state)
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
            LOGGER.info("no SIP lamp SUBSCRIBE dialog for trunk=%s; lamp state=%s held", trunk_id, lamp_state)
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
        elif message.startswith("INVITE"):
            self._handle_invite(message, addr, transport, conn)
        elif message.startswith("OPTIONS"):
            self._handle_options(message, addr, transport, conn)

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
            "Allow-Events: message-summary, call-info, line-seize\r\n"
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
        event_name = event.split(";", 1)[0].strip().lower()
        is_call_info = event_name == "call-info"
        is_line_seize = event_name == "line-seize"
        expires_seconds = _subscription_expires(
            message,
            default=self.subscription_expires_seconds,
            maximum=self.subscription_expires_seconds,
        )
        recovered_in_dialog = False
        if is_call_info or is_line_seize:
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
                LOGGER.info("removed SIP %s dialog %s by SUBSCRIBE expires=0", event_name, key)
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
        if not (is_call_info or is_line_seize):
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
                event=event_name,
                transport=transport,
                cseq=next_cseq,
                expires_at=time.time() + expires_seconds,
                expires_seconds=expires_seconds,
                aastra_id=get_header_value(message, "X-Aastra-Id"),
            )
        LOGGER.info(
            "stored SIP %s dialog %s trunk=%s phone=%s:%s appearance=%s x_aastra_id=%s",
            event_name,
            key,
            user,
            phone_ip,
            phone_port,
            self.dialogs[key].appearance_index,
            bool(self.dialogs[key].aastra_id),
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
        if is_line_seize and self.line_seize_invite_prompt_enabled and expires_seconds > 0:
            threading.Thread(
                target=self._call_phone_status_prompt,
                args=(dialog, last_state),
                daemon=True,
            ).start()

    def _handle_options(
        self,
        message: str,
        addr: tuple[str, int],
        transport: str,
        conn: socket.socket | None = None,
    ) -> None:
        response = (
            "SIP/2.0 200 OK\r\n"
            f"{get_header(message, 'Via')}\r\n"
            f"{get_header(message, 'From')}\r\n"
            f"{get_header(message, 'To')}\r\n"
            f"{get_header(message, 'Call-ID')}\r\n"
            f"{get_header(message, 'CSeq')}\r\n"
            "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS, REGISTER, SUBSCRIBE, NOTIFY\r\n"
            "Accept: application/sdp\r\n"
            "Content-Length: 0\r\n"
            "\r\n"
        )
        self._send_response(response, addr, transport, conn)

    def _handle_invite(
        self,
        message: str,
        addr: tuple[str, int],
        transport: str,
        conn: socket.socket | None = None,
    ) -> None:
        trunk_id = _user_from_request_uri(message) or _user_from_to_header(get_header_value(message, "To"))
        media_ip, media_port = _sdp_audio_endpoint(message, addr[0])
        if not trunk_id or media_port <= 0:
            self._send_simple_sip_response("488 Not Acceptable Here", message, addr, transport, conn)
            LOGGER.warning("SIP INVITE rejected via %s from %s:%s trunk=%s media=%s:%s", transport.upper(), addr[0], addr[1], trunk_id, media_ip, media_port)
            return

        with self._lock:
            lamp_state = self._last_lamp_state_by_trunk.get(trunk_id, "idle")
        prompt_state = "busy" if lamp_state == "seized" else "idle"
        rtp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rtp_sock.bind((self.listen_ip, 0))
        local_rtp_port = rtp_sock.getsockname()[1]
        sdp = _answer_sdp(self.server_ip, local_rtp_port)
        tagged_to_header = _replace_or_add_tag(
            get_header_value(message, "To"),
            _dialog_tag(trunk_id, get_header_value(message, "Call-ID")),
        )
        response = (
            "SIP/2.0 200 OK\r\n"
            f"{get_header(message, 'Via')}\r\n"
            f"{get_header(message, 'From')}\r\n"
            f"To: {tagged_to_header}\r\n"
            f"{get_header(message, 'Call-ID')}\r\n"
            f"{get_header(message, 'CSeq')}\r\n"
            f"Contact: <sip:{trunk_id}@{self.server_ip}:{self.listen_port}>\r\n"
            "Content-Type: application/sdp\r\n"
            f"Content-Length: {len(sdp.encode())}\r\n"
            "\r\n"
            f"{sdp}"
        )
        self._send_response(response, addr, transport, conn)
        LOGGER.info(
            "SIP INVITE answered trunk=%s state=%s via %s RTP %s:%s",
            trunk_id,
            prompt_state,
            transport.upper(),
            media_ip,
            media_port,
        )
        threading.Thread(
            target=self._play_invite_prompt,
            args=(rtp_sock, (media_ip, media_port), prompt_state, message, tagged_to_header, addr, transport),
            daemon=True,
        ).start()

    def _send_simple_sip_response(
        self,
        status: str,
        message: str,
        addr: tuple[str, int],
        transport: str,
        conn: socket.socket | None = None,
    ) -> None:
        response = (
            f"SIP/2.0 {status}\r\n"
            f"{get_header(message, 'Via')}\r\n"
            f"{get_header(message, 'From')}\r\n"
            f"{get_header(message, 'To')}\r\n"
            f"{get_header(message, 'Call-ID')}\r\n"
            f"{get_header(message, 'CSeq')}\r\n"
            "Content-Length: 0\r\n"
            "\r\n"
        )
        self._send_response(response, addr, transport, conn)

    def _play_invite_prompt(
        self,
        rtp_sock: socket.socket,
        media_addr: tuple[str, int],
        prompt_state: str,
        invite_message: str,
        tagged_to_header: str,
        sip_addr: tuple[str, int],
        transport: str,
    ) -> None:
        try:
            _send_prompt_rtp(rtp_sock, media_addr, prompt_state, self.invite_prompt_seconds)
        except OSError as exc:
            LOGGER.warning("failed to send SIP INVITE prompt RTP to %s:%s: %s", media_addr[0], media_addr[1], exc)
        finally:
            rtp_sock.close()
        self._send_invite_bye(invite_message, tagged_to_header, sip_addr, transport)

    def _call_phone_status_prompt(self, dialog: SipDialog, lamp_state: str) -> None:
        if dialog.transport != "udp":
            LOGGER.info("skip line-seize status prompt INVITE for non-UDP dialog transport=%s", dialog.transport)
            return
        prompt_state = "busy" if lamp_state == "seized" else "idle"
        sip_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rtp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sip_sock.bind((self.listen_ip, 0))
            sip_sock.settimeout(self.line_seize_invite_timeout_seconds)
            rtp_sock.bind((self.listen_ip, 0))
            local_sip_port = sip_sock.getsockname()[1]
            local_rtp_port = rtp_sock.getsockname()[1]
            call_id = f"status-{int(time.time() * 1000)}-{random.randint(100000, 999999)}"
            branch = f"z9hG4bKstatus{random.randint(100000, 999999)}"
            from_tag = f"pycall{random.randint(100000, 999999)}"
            from_header = f"<sip:{dialog.user}@{self.server_ip}:{self.listen_port}>;tag={from_tag}"
            to_header = f"<sip:{dialog.user}@{dialog.phone_ip}:{dialog.phone_port}>"
            sdp = _answer_sdp(self.server_ip, local_rtp_port)
            invite = _outbound_invite_message(
                user=dialog.user,
                phone_ip=dialog.phone_ip,
                phone_port=dialog.phone_port,
                server_ip=self.server_ip,
                contact_port=self.listen_port,
                local_sip_port=local_sip_port,
                call_id=call_id,
                branch=branch,
                from_header=from_header,
                to_header=to_header,
                sdp=sdp,
            )
            sip_addr = (dialog.phone_ip, dialog.phone_port)
            sip_sock.sendto(invite.encode(), sip_addr)
            LOGGER.info("SIP line-seize status INVITE sent to %s:%s trunk=%s state=%s", dialog.phone_ip, dialog.phone_port, dialog.user, prompt_state)

            response = _recv_matching_sip_response(sip_sock, call_id, "INVITE")
            if not response.startswith("SIP/2.0 200"):
                LOGGER.warning("SIP line-seize status INVITE rejected trunk=%s response=%s", dialog.user, response.splitlines()[0] if response else "timeout")
                return
            media_ip, media_port = _sdp_audio_endpoint(response, dialog.phone_ip)
            if media_port <= 0:
                LOGGER.warning("SIP line-seize status INVITE has no RTP endpoint trunk=%s", dialog.user)
                return
            remote_to_header = get_header_value(response, "To") or to_header
            ack = _outbound_ack_message(
                user=dialog.user,
                phone_ip=dialog.phone_ip,
                phone_port=dialog.phone_port,
                server_ip=self.server_ip,
                contact_port=self.listen_port,
                local_sip_port=local_sip_port,
                call_id=call_id,
                from_header=from_header,
                to_header=remote_to_header,
            )
            sip_sock.sendto(ack.encode(), sip_addr)
            _send_prompt_rtp(rtp_sock, (media_ip, media_port), prompt_state, self.invite_prompt_seconds)
            bye = _outbound_bye_message(
                user=dialog.user,
                phone_ip=dialog.phone_ip,
                phone_port=dialog.phone_port,
                server_ip=self.server_ip,
                contact_port=self.listen_port,
                local_sip_port=local_sip_port,
                call_id=call_id,
                from_header=from_header,
                to_header=remote_to_header,
            )
            sip_sock.sendto(bye.encode(), sip_addr)
            LOGGER.info("SIP line-seize status prompt completed trunk=%s state=%s", dialog.user, prompt_state)
        except socket.timeout:
            LOGGER.warning("SIP line-seize status INVITE timed out trunk=%s phone=%s:%s", dialog.user, dialog.phone_ip, dialog.phone_port)
        except OSError as exc:
            LOGGER.warning("SIP line-seize status INVITE failed trunk=%s phone=%s:%s: %s", dialog.user, dialog.phone_ip, dialog.phone_port, exc)
        finally:
            sip_sock.close()
            rtp_sock.close()

    def _send_invite_bye(
        self,
        invite_message: str,
        tagged_to_header: str,
        addr: tuple[str, int],
        transport: str,
    ) -> None:
        from_header = get_header_value(invite_message, "From")
        call_id = get_header_value(invite_message, "Call-ID")
        request_user = _user_from_request_uri(invite_message) or "status"
        cseq = _next_dialog_cseq(invite_message)
        bye = (
            f"BYE sip:{request_user}@{addr[0]}:{addr[1]} SIP/2.0\r\n"
            f"Via: SIP/2.0/{transport.upper()} {self.server_ip}:{self.listen_port};branch=z9hG4bKbye{random.randint(100000, 999999)}\r\n"
            "Max-Forwards: 70\r\n"
            f"From: {tagged_to_header}\r\n"
            f"To: {from_header}\r\n"
            f"Call-ID: {call_id}\r\n"
            f"CSeq: {cseq} BYE\r\n"
            f"Contact: <sip:{request_user}@{self.server_ip}:{self.listen_port}>\r\n"
            "Content-Length: 0\r\n"
            "\r\n"
        )
        try:
            self._send_notify(bye, addr, transport)
        except OSError as exc:
            LOGGER.warning("failed to send SIP BYE after status prompt to %s:%s: %s", addr[0], addr[1], exc)

    def _notify(self, dialog: SipDialog, lamp_state: str) -> PhoneDeliveryResult:
        if dialog.event == "line-seize":
            return self._notify_line_seize(dialog, lamp_state)
        return self._notify_call_info(dialog, lamp_state)

    def _notify_call_info(self, dialog: SipDialog, lamp_state: str) -> PhoneDeliveryResult:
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

    def _notify_line_seize(self, dialog: SipDialog, lamp_state: str) -> PhoneDeliveryResult:
        x_aastra_id = _line_seize_aastra_id(dialog.aastra_id, lamp_state)
        headers = ""
        if x_aastra_id:
            headers = f"X-Aastra-Id: {x_aastra_id}\r\n"
        notify = (
            f"NOTIFY sip:{dialog.user}@{dialog.phone_ip}:{dialog.phone_port} SIP/2.0\r\n"
            f"Via: SIP/2.0/{dialog.transport.upper()} {dialog.server_ip}:{self.listen_port};branch=z9hG4bKline{dialog.user}{dialog.cseq}\r\n"
            "Max-Forwards: 70\r\n"
            f"From: {dialog.to_header}\r\n"
            f"To: {dialog.from_header}\r\n"
            f"Call-ID: {dialog.call_id}\r\n"
            f"CSeq: {dialog.cseq} NOTIFY\r\n"
            "Event: line-seize\r\n"
            f"Subscription-State: active;expires={_remaining_expires(dialog)}\r\n"
            f"{headers}"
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
        LOGGER.info("SIP line-seize NOTIFY %s sent via %s to %s", lamp_state, dialog.transport.upper(), endpoint.name)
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


def _user_from_request_uri(message: str) -> str:
    request_line = message.split("\r\n", 1)[0]
    parts = request_line.split()
    if len(parts) < 2 or "sip:" not in parts[1]:
        return ""
    uri = parts[1].split("sip:", 1)[1].split(";", 1)[0]
    if "@" in uri:
        return uri.split("@", 1)[0]
    return uri


def _sdp_audio_endpoint(message: str, fallback_ip: str) -> tuple[str, int]:
    body = message.split("\r\n\r\n", 1)[1] if "\r\n\r\n" in message else ""
    media_ip = fallback_ip
    media_port = 0
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if line.startswith("c="):
            parts = line.split()
            if parts:
                media_ip = parts[-1]
        elif line.startswith("m=audio"):
            parts = line.split()
            if len(parts) >= 2:
                media_port = _safe_port(parts[1], 0)
    return media_ip, media_port


def _answer_sdp(server_ip: str, rtp_port: int) -> str:
    return (
        "v=0\r\n"
        f"o=FlexcomMxoneCstaProxy 0 0 IN IP4 {server_ip}\r\n"
        "s=Flexcom MX-ONE CSTA Proxy\r\n"
        f"c=IN IP4 {server_ip}\r\n"
        "t=0 0\r\n"
        f"m=audio {rtp_port} RTP/AVP 0\r\n"
        "a=rtpmap:0 PCMU/8000\r\n"
        "a=sendonly\r\n"
    )


def _outbound_invite_message(
    *,
    user: str,
    phone_ip: str,
    phone_port: int,
    server_ip: str,
    contact_port: int,
    local_sip_port: int,
    call_id: str,
    branch: str,
    from_header: str,
    to_header: str,
    sdp: str,
) -> str:
    return (
        f"INVITE sip:{user}@{phone_ip}:{phone_port} SIP/2.0\r\n"
        f"Via: SIP/2.0/UDP {server_ip}:{local_sip_port};branch={branch}\r\n"
        "Max-Forwards: 70\r\n"
        f"From: {from_header}\r\n"
        f"To: {to_header}\r\n"
        f"Call-ID: {call_id}\r\n"
        "CSeq: 1 INVITE\r\n"
        f"Contact: <sip:{user}@{server_ip}:{contact_port}>\r\n"
        "Allow: ACK, BYE, CANCEL, OPTIONS\r\n"
        "Content-Type: application/sdp\r\n"
        f"Content-Length: {len(sdp.encode())}\r\n"
        "\r\n"
        f"{sdp}"
    )


def _outbound_ack_message(
    *,
    user: str,
    phone_ip: str,
    phone_port: int,
    server_ip: str,
    contact_port: int,
    local_sip_port: int,
    call_id: str,
    from_header: str,
    to_header: str,
) -> str:
    return _outbound_dialog_request(
        method="ACK",
        cseq=1,
        user=user,
        phone_ip=phone_ip,
        phone_port=phone_port,
        server_ip=server_ip,
        contact_port=contact_port,
        local_sip_port=local_sip_port,
        call_id=call_id,
        from_header=from_header,
        to_header=to_header,
    )


def _outbound_bye_message(
    *,
    user: str,
    phone_ip: str,
    phone_port: int,
    server_ip: str,
    contact_port: int,
    local_sip_port: int,
    call_id: str,
    from_header: str,
    to_header: str,
) -> str:
    return _outbound_dialog_request(
        method="BYE",
        cseq=2,
        user=user,
        phone_ip=phone_ip,
        phone_port=phone_port,
        server_ip=server_ip,
        contact_port=contact_port,
        local_sip_port=local_sip_port,
        call_id=call_id,
        from_header=from_header,
        to_header=to_header,
    )


def _outbound_dialog_request(
    *,
    method: str,
    cseq: int,
    user: str,
    phone_ip: str,
    phone_port: int,
    server_ip: str,
    contact_port: int,
    local_sip_port: int,
    call_id: str,
    from_header: str,
    to_header: str,
) -> str:
    return (
        f"{method} sip:{user}@{phone_ip}:{phone_port} SIP/2.0\r\n"
        f"Via: SIP/2.0/UDP {server_ip}:{local_sip_port};branch=z9hG4bK{method.lower()}{random.randint(100000, 999999)}\r\n"
        "Max-Forwards: 70\r\n"
        f"From: {from_header}\r\n"
        f"To: {to_header}\r\n"
        f"Call-ID: {call_id}\r\n"
        f"CSeq: {cseq} {method}\r\n"
        f"Contact: <sip:{user}@{server_ip}:{contact_port}>\r\n"
        "Content-Length: 0\r\n"
        "\r\n"
    )


def _recv_matching_sip_response(sock: socket.socket, call_id: str, method: str) -> str:
    deadline = time.time() + 3.0
    last_response = ""
    while time.time() < deadline:
        data, _addr = sock.recvfrom(65535)
        response = data.decode(errors="ignore")
        if get_header_value(response, "Call-ID") != call_id:
            continue
        cseq = get_header_value(response, "CSeq")
        if method.upper() not in cseq.upper():
            continue
        last_response = response
        if response.startswith("SIP/2.0 1"):
            continue
        return response
    return last_response


def _send_prompt_rtp(
    rtp_sock: socket.socket,
    media_addr: tuple[str, int],
    prompt_state: str,
    seconds: float,
) -> None:
    packets = _prompt_rtp_packets(prompt_state, seconds)
    sequence = random.randint(0, 65535)
    timestamp = random.randint(0, 2_147_000_000)
    ssrc = random.randint(1, 2_147_483_647)
    for payload in packets:
        header = (
            bytes([0x80, 0x00])
            + sequence.to_bytes(2, "big")
            + timestamp.to_bytes(4, "big")
            + ssrc.to_bytes(4, "big")
        )
        rtp_sock.sendto(header + payload, media_addr)
        sequence = (sequence + 1) & 0xFFFF
        timestamp = (timestamp + len(payload)) & 0xFFFFFFFF
        time.sleep(0.02)


def _prompt_rtp_packets(prompt_state: str, seconds: float) -> list[bytes]:
    samples = _load_prompt_samples(prompt_state)
    if not samples:
        samples = _tone_samples(prompt_state, seconds)
    packets: list[bytes] = []
    frame_size = 160
    for offset in range(0, len(samples), frame_size):
        frame = samples[offset : offset + frame_size]
        if len(frame) < frame_size:
            frame = frame + [0] * (frame_size - len(frame))
        packets.append(bytes(_linear16_to_ulaw(sample) for sample in frame))
    return packets


def _load_prompt_samples(prompt_state: str) -> list[int]:
    for base in _prompt_audio_dirs():
        path = base / f"{prompt_state}.wav"
        if path.exists():
            try:
                return _read_wav_as_8k_mono(path)
            except (OSError, wave.Error, ValueError) as exc:
                LOGGER.warning("failed to read SIP prompt audio %s: %s", path, exc)
    return []


def _prompt_audio_dirs() -> list[Path]:
    here = Path(__file__).resolve()
    return [
        Path.cwd() / "assets" / "audio",
        here.parents[1] / "assets" / "audio",
        here.parent / "assets" / "audio",
    ]


def _read_wav_as_8k_mono(path: Path) -> list[int]:
    with wave.open(str(path), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        source_rate = wav_file.getframerate()
        if sample_width not in {1, 2}:
            raise ValueError("only 8-bit or 16-bit PCM WAV is supported")
        frames = wav_file.readframes(wav_file.getnframes())
    samples: list[int] = []
    step = sample_width * channels
    for offset in range(0, len(frames), step):
        channel_samples: list[int] = []
        for channel in range(channels):
            start = offset + channel * sample_width
            raw = frames[start : start + sample_width]
            if sample_width == 1:
                channel_samples.append((raw[0] - 128) << 8)
            else:
                channel_samples.append(int.from_bytes(raw, "little", signed=True))
        samples.append(sum(channel_samples) // len(channel_samples))
    if source_rate == 8000:
        return samples
    ratio = source_rate / 8000
    output_len = int(len(samples) / ratio)
    return [samples[min(int(index * ratio), len(samples) - 1)] for index in range(output_len)]


def _tone_samples(prompt_state: str, seconds: float) -> list[int]:
    sample_rate = 8000
    frequency = 660 if prompt_state == "busy" else 440
    total = int(sample_rate * seconds)
    samples: list[int] = []
    for index in range(total):
        segment = (index // 800) % 2
        amplitude = 9000 if segment == 0 else 2500
        samples.append(int(amplitude * math.sin(2 * math.pi * frequency * index / sample_rate)))
    return samples


def _linear16_to_ulaw(sample: int) -> int:
    bias = 0x84
    clip = 32635
    sample = max(-clip, min(clip, sample))
    sign = 0x80 if sample < 0 else 0
    if sample < 0:
        sample = -sample
    sample += bias
    exponent = 7
    mask = 0x4000
    while exponent > 0 and not (sample & mask):
        mask >>= 1
        exponent -= 1
    mantissa = (sample >> (exponent + 3)) & 0x0F
    return (~(sign | (exponent << 4) | mantissa)) & 0xFF


def _next_dialog_cseq(message: str) -> int:
    current = _recovered_notify_cseq(message)
    return min(current + 1, 2_147_483_647)


def _line_seize_aastra_id(header_value: str, lamp_state: str) -> str:
    txf_status = "FFFF" if lamp_state == "seized" else "0000"
    if not header_value:
        return f'TxfStatus="{txf_status}"'
    return _replace_header_parameter(header_value, "TxfStatus", txf_status)


def _replace_header_parameter(header_value: str, name: str, value: str) -> str:
    parts = header_value.split()
    replaced = False
    output: list[str] = []
    prefix = name.lower() + "="
    for part in parts:
        if part.lower().startswith(prefix):
            output.append(f'{name}="{value}"')
            replaced = True
        else:
            output.append(part)
    if not replaced:
        output.append(f'{name}="{value}"')
    return " ".join(output)


def _default_server_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("8.8.8.8", 80))
            return str(probe.getsockname()[0])
    except OSError:
        return "127.0.0.1"
