from __future__ import annotations

import argparse
import logging
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from csta.app_config import default_config_path, load_config
from csta.app_logging import configure_logging
from csta.diagnostic import format_results, run_diagnostics
from csta.paths import app_base_dir
from csta.proxy_app import run_proxy
from windows_service import SERVICE_DESCRIPTION, SERVICE_DISPLAY_NAME, SERVICE_NAME, run_service_dispatcher


def main() -> int:
    parser = argparse.ArgumentParser(description="Flexcom MX-ONE CSTA Proxy")
    parser.add_argument("--config", help="Path to config.yaml")
    parser.add_argument("--run-console", action="store_true")
    parser.add_argument("--install-service", action="store_true")
    parser.add_argument("--uninstall-service", action="store_true")
    parser.add_argument("--start", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--restart", action="store_true")
    parser.add_argument("--diagnostic", action="store_true")
    parser.add_argument("--service-run", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.service_run or (getattr(sys, "frozen", False) and len(sys.argv) == 1):
        run_service_dispatcher()
        return 0

    base_dir = app_base_dir()
    config_path = Path(args.config) if args.config else default_config_path(base_dir)

    if args.install_service:
        return install_service()
    if args.uninstall_service:
        return uninstall_service()
    if args.start:
        run_sc_config_start()
        return run_sc("start", SERVICE_NAME)
    if args.stop:
        return run_sc("stop", SERVICE_NAME)
    if args.restart:
        stop_code = run_sc("stop", SERVICE_NAME, allow_failure=True)
        run_sc_config_start()
        start_code = run_sc("start", SERVICE_NAME)
        return start_code or stop_code

    config = load_config(config_path)
    configure_logging(config.logging, base_dir)

    if args.diagnostic:
        print(format_results(run_diagnostics(config)))
        return 0

    if args.run_console or not any(
        [
            args.install_service,
            args.uninstall_service,
            args.start,
            args.stop,
            args.restart,
            args.diagnostic,
        ]
    ):
        return run_console(config)

    parser.print_help()
    return 1


def run_console(config) -> int:
    stop_event = threading.Event()

    def request_stop(_signum, _frame) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    logging.getLogger(__name__).info("running in console mode")
    run_proxy(config, stop_event)
    return 0


def install_service() -> int:
    exe = Path(sys.executable).resolve()
    if not getattr(sys, "frozen", False):
        exe = Path(__file__).resolve()
        bin_path = f'"{sys.executable}" "{exe}" --service-run'
    else:
        bin_path = f'"{exe}"'
    run_sc("stop", SERVICE_NAME, allow_failure=True)
    run_sc("delete", SERVICE_NAME, allow_failure=True)
    time.sleep(2.0)
    commands = [
        [
            "sc",
            "create",
            SERVICE_NAME,
            f"binPath= {bin_path}",
            "type=",
            "own",
            "obj=",
            "LocalSystem",
            "start=",
            "auto",
            f"DisplayName= {SERVICE_DISPLAY_NAME}",
        ],
        ["sc", "config", SERVICE_NAME, "start=", "auto"],
        [
            "reg",
            "add",
            rf"HKLM\SYSTEM\CurrentControlSet\Services\{SERVICE_NAME}",
            "/v",
            "DelayedAutoStart",
            "/t",
            "REG_DWORD",
            "/d",
            "0",
            "/f",
        ],
        ["sc", "description", SERVICE_NAME, SERVICE_DESCRIPTION],
        ["sc", "triggerinfo", SERVICE_NAME, "delete"],
        ["sc", "failure", SERVICE_NAME, "reset=", "86400", "actions=", "restart/60000/restart/60000/restart/60000"],
    ]
    for command in commands:
        code = subprocess.call(command)
        if command[:3] == ["sc", "triggerinfo", SERVICE_NAME] and code != 0:
            continue
        if code != 0:
            return code
    return 0


def uninstall_service() -> int:
    run_sc("stop", SERVICE_NAME, allow_failure=True)
    return run_sc("delete", SERVICE_NAME)


def run_sc(action: str, service_name: str, allow_failure: bool = False) -> int:
    code = subprocess.call(["sc", action, service_name])
    if allow_failure:
        return 0
    return code


def run_sc_config_start() -> None:
    subprocess.call(["sc", "config", SERVICE_NAME, "start=", "auto"])
    subprocess.call(
        [
            "reg",
            "add",
            rf"HKLM\SYSTEM\CurrentControlSet\Services\{SERVICE_NAME}",
            "/v",
            "DelayedAutoStart",
            "/t",
            "REG_DWORD",
            "/d",
            "0",
            "/f",
        ]
    )
    subprocess.call(["sc", "triggerinfo", SERVICE_NAME, "delete"])


if __name__ == "__main__":
    raise SystemExit(main())
