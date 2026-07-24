from __future__ import annotations

import logging
import threading
from typing import Any

from csta.app_config import default_config_path, load_config
from csta.app_logging import configure_logging
from csta.paths import app_base_dir
from csta.proxy_app import run_proxy


SERVICE_NAME = "FlexcomMxoneCstaProxy"
SERVICE_DISPLAY_NAME = "Flexcom MX-ONE CSTA Proxy"
SERVICE_DESCRIPTION = "Mitel MX-ONE CSTA Proxy Service"


def _load_pywin32_service_modules() -> tuple[Any, Any, Any, Any]:
    try:
        import servicemanager  # type: ignore
        import win32event  # type: ignore
        import win32service  # type: ignore
        import win32serviceutil  # type: ignore
    except ImportError as exc:
        raise RuntimeError("pywin32 is required for Windows service mode") from exc
    return servicemanager, win32event, win32service, win32serviceutil


try:
    _servicemanager, _win32event, _win32service, _win32serviceutil = _load_pywin32_service_modules()
except RuntimeError:
    _servicemanager = None
    _win32event = None
    _win32service = None
    _win32serviceutil = None


if _win32serviceutil is not None:
    _ServiceFrameworkBase = _win32serviceutil.ServiceFramework
else:
    _ServiceFrameworkBase = object


class FlexcomMxoneCstaProxyService(_ServiceFrameworkBase):
    _svc_name_ = SERVICE_NAME
    _svc_display_name_ = SERVICE_DISPLAY_NAME
    _svc_description_ = SERVICE_DESCRIPTION

    def __init__(self, args) -> None:
        if _win32serviceutil is None or _win32event is None:
            raise RuntimeError("pywin32 is required for Windows service mode")
        _win32serviceutil.ServiceFramework.__init__(self, args)
        self.stop_event_handle = _win32event.CreateEvent(None, 0, 0, None)
        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None

    def SvcStop(self) -> None:
        if _win32service is None or _win32event is None:
            raise RuntimeError("pywin32 is required for Windows service mode")
        self.ReportServiceStatus(_win32service.SERVICE_STOP_PENDING)
        self.stop_event.set()
        _win32event.SetEvent(self.stop_event_handle)

    def SvcDoRun(self) -> None:
        if _servicemanager is None or _win32event is None:
            raise RuntimeError("pywin32 is required for Windows service mode")
        _servicemanager.LogInfoMsg(f"{SERVICE_NAME} starting")
        base_dir = app_base_dir()
        config = load_config(default_config_path(base_dir))
        configure_logging(config.logging, base_dir)
        self.worker = threading.Thread(
            target=run_proxy,
            args=(config, self.stop_event),
            daemon=True,
        )
        self.worker.start()
        _win32event.WaitForSingleObject(self.stop_event_handle, _win32event.INFINITE)
        if self.worker is not None:
            self.worker.join(timeout=15.0)
        logging.getLogger(__name__).info("%s service stopped", SERVICE_NAME)
        _servicemanager.LogInfoMsg(f"{SERVICE_NAME} stopped")


def run_service_dispatcher() -> None:
    if _servicemanager is None:
        raise RuntimeError("pywin32 is required for Windows service mode")
    _servicemanager.Initialize()
    _servicemanager.PrepareToHostSingle(FlexcomMxoneCstaProxyService)
    _servicemanager.StartServiceCtrlDispatcher()
