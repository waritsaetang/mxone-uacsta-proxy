from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


APP_NAME = "Flexcom MX-ONE CSTA Proxy"
APP_VERSION = "1.0.0"
DEFAULT_CONFIG_NAME = "config.yaml"


@dataclass(frozen=True)
class LoggingConfig:
    level: str = "INFO"
    path: str = "logs/proxy.log"
    max_size_mb: int = 20
    backup_files: int = 10


@dataclass(frozen=True)
class MxoneConfig:
    host: str
    csta_port: int = 8882


@dataclass(frozen=True)
class SipConfig:
    listen_ip: str = "0.0.0.0"
    listen_port: int = 5060


@dataclass(frozen=True)
class AppConfig:
    mxone: MxoneConfig
    sip: SipConfig
    logging: LoggingConfig = LoggingConfig()
    name: str = APP_NAME
    version: str = APP_VERSION


def default_config_path(base_dir: str | Path | None = None) -> Path:
    return Path(base_dir or Path.cwd()) / DEFAULT_CONFIG_NAME


def load_config(path: str | Path) -> AppConfig:
    values = _parse_simple_yaml(Path(path).read_text(encoding="utf-8"))
    mxone = values.get("mxone", {})
    sip = values.get("sip", {})
    logging_cfg = values.get("logging", {})
    host = str(mxone.get("host", "")).strip()
    if not host:
        raise ValueError("config.yaml is missing mxone.host")
    return AppConfig(
        mxone=MxoneConfig(
            host=host,
            csta_port=int(mxone.get("csta_port", 8882)),
        ),
        sip=SipConfig(
            listen_ip=str(sip.get("listen_ip", "0.0.0.0")),
            listen_port=int(sip.get("listen_port", 5060)),
        ),
        logging=LoggingConfig(
            level=str(logging_cfg.get("level", "INFO")),
            path=str(logging_cfg.get("path", "logs/proxy.log")),
            max_size_mb=int(logging_cfg.get("max_size_mb", 20)),
            backup_files=int(logging_cfg.get("backup_files", 10)),
        ),
        name=str(values.get("application", {}).get("name", APP_NAME)),
        version=str(values.get("application", {}).get("version", APP_VERSION)),
    )


def write_config(path: str | Path, mxone_host: str, mxone_port: int, sip_port: int) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "\n".join(
            [
                "application:",
                f"  name: {APP_NAME}",
                f"  version: {APP_VERSION}",
                "",
                "mxone:",
                f"  host: {mxone_host}",
                f"  csta_port: {int(mxone_port)}",
                "",
                "sip:",
                "  listen_ip: 0.0.0.0",
                f"  listen_port: {int(sip_port)}",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _parse_simple_yaml(text: str) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    current: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if not line.startswith(" ") and line.endswith(":"):
            current = line[:-1].strip()
            result[current] = {}
            continue
        if current is None or ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[current][key.strip()] = _coerce_value(value.strip())
    return result


def _coerce_value(value: str) -> object:
    if value.isdigit():
        return int(value)
    lowered = value.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    return value.strip('"').strip("'")
