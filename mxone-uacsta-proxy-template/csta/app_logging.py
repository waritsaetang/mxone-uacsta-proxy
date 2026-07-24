from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from .app_config import LoggingConfig


def configure_logging(config: LoggingConfig, base_dir: str | Path | None = None) -> None:
    log_level = getattr(logging, config.level.upper(), logging.INFO)
    log_path = Path(config.path)
    if not log_path.is_absolute():
        log_path = Path(base_dir or Path.cwd()) / log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(log_level)

    file_handler = logging.handlers.RotatingFileHandler(
        log_path,
        maxBytes=config.max_size_mb * 1024 * 1024,
        backupCount=config.backup_files,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)

    event_handler = _windows_event_handler()
    if event_handler is not None:
        event_handler.setFormatter(formatter)
        root.addHandler(event_handler)


def _windows_event_handler() -> logging.Handler | None:
    try:
        import win32evtlog  # type: ignore
        import win32evtlogutil  # type: ignore
    except Exception:
        return None

    class WindowsEventLogHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            try:
                win32evtlogutil.ReportEvent(
                    "FlexcomMxoneCstaProxy",
                    1,
                    eventCategory=0,
                    eventType=win32evtlog.EVENTLOG_WARNING_TYPE,
                    strings=[self.format(record)],
                )
            except Exception:
                self.handleError(record)

    return WindowsEventLogHandler(level=logging.WARNING)
