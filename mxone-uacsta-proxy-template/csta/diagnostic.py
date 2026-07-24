from __future__ import annotations

import socket
from dataclasses import dataclass

from .app_config import AppConfig
from .csta_client import CstaClient


@dataclass(frozen=True)
class DiagnosticResult:
    name: str
    ok: bool
    detail: str


def run_diagnostics(config: AppConfig) -> list[DiagnosticResult]:
    return [
        test_tcp_connection(config),
        test_csta_system_register(config),
        test_csta_system_status(config),
        test_sip_udp_binding(config),
        test_sip_tcp_binding(config),
    ]


def format_results(results: list[DiagnosticResult]) -> str:
    lines = []
    for result in results:
        status = "PASS" if result.ok else "FAIL"
        lines.append(f"[{status}] {result.name}: {result.detail}")
    return "\n".join(lines)


def test_tcp_connection(config: AppConfig) -> DiagnosticResult:
    try:
        with socket.create_connection(
            (config.mxone.host, config.mxone.csta_port),
            timeout=5.0,
        ):
            return DiagnosticResult(
                "MX-ONE TCP connection",
                True,
                f"Connected to {config.mxone.host}:{config.mxone.csta_port}",
            )
    except OSError as exc:
        return DiagnosticResult("MX-ONE TCP connection", False, str(exc))


def test_csta_system_register(config: AppConfig) -> DiagnosticResult:
    client = CstaClient(config.mxone.host, port=config.mxone.csta_port, timeout=5.0)
    try:
        client.connect()
        client.system_register()
        response = client.wait_event()
        ok = response.name == "SystemRegisterResponse"
        return DiagnosticResult(
            "CSTA SystemRegister",
            ok,
            response.name if ok else f"{response.name} {response.fields}",
        )
    except Exception as exc:
        return DiagnosticResult("CSTA SystemRegister", False, str(exc))
    finally:
        client.disconnect()


def test_csta_system_status(config: AppConfig) -> DiagnosticResult:
    client = CstaClient(config.mxone.host, port=config.mxone.csta_port, timeout=5.0)
    try:
        client.connect()
        client.request_system_status(0)
        response = client.wait_event()
        ok = response.name == "RequestSystemStatusResponse"
        return DiagnosticResult(
            "CSTA RequestSystemStatus",
            ok,
            response.name if ok else f"{response.name} {response.fields}",
        )
    except Exception as exc:
        return DiagnosticResult("CSTA RequestSystemStatus", False, str(exc))
    finally:
        client.disconnect()


def test_sip_udp_binding(config: AppConfig) -> DiagnosticResult:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind((config.sip.listen_ip, config.sip.listen_port))
        return DiagnosticResult(
            "SIP UDP listener binding",
            True,
            f"Can bind UDP {config.sip.listen_ip}:{config.sip.listen_port}",
        )
    except OSError as exc:
        return DiagnosticResult("SIP UDP listener binding", False, str(exc))
    finally:
        sock.close()


def test_sip_tcp_binding(config: AppConfig) -> DiagnosticResult:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((config.sip.listen_ip, config.sip.listen_port))
        return DiagnosticResult(
            "SIP TCP listener binding",
            True,
            f"Can bind TCP {config.sip.listen_ip}:{config.sip.listen_port}",
        )
    except OSError as exc:
        return DiagnosticResult("SIP TCP listener binding", False, str(exc))
    finally:
        sock.close()
