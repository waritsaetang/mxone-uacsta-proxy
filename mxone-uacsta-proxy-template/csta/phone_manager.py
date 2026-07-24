from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .trunk_state import TrunkSnapshot

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class PhoneEndpoint:
    name: str
    url: str
    method: str = "POST"
    timeout: float = 3.0
    enabled: bool = True


@dataclass(frozen=True)
class PhoneDeliveryResult:
    endpoint: PhoneEndpoint
    ok: bool
    status_code: int | None = None
    error: str | None = None


class PhoneManager:
    """Broadcast trunk state updates to multiple phone-facing endpoints.

    The endpoint URL can contain Python format placeholders such as
    ``{trunk_id}``, ``{status}``, and ``{active_call_count}`` for simple phone
    action-URI style integrations. POST endpoints receive the full snapshot as
    JSON.
    """

    def __init__(self, endpoints: list[PhoneEndpoint] | None = None) -> None:
        self.endpoints = endpoints or []

    def add_endpoint(self, endpoint: PhoneEndpoint) -> None:
        self.endpoints.append(endpoint)

    def broadcast(self, snapshot: TrunkSnapshot) -> list[PhoneDeliveryResult]:
        results: list[PhoneDeliveryResult] = []
        for endpoint in self.endpoints:
            if not endpoint.enabled:
                continue
            results.append(self._deliver(endpoint, snapshot))
        return results

    def _deliver(
        self,
        endpoint: PhoneEndpoint,
        snapshot: TrunkSnapshot,
    ) -> PhoneDeliveryResult:
        payload = snapshot.as_dict()
        url = _format_url(endpoint.url, payload)
        method = endpoint.method.upper()
        data: bytes | None = None
        headers: dict[str, str] = {}

        if method == "GET":
            separator = "&" if "?" in url else "?"
            url = f"{url}{separator}{urlencode(_compact_payload(payload))}"
        else:
            data = json.dumps(payload, sort_keys=True).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=endpoint.timeout) as response:
                status_code = int(response.status)
            ok = 200 <= status_code < 300
            if not ok:
                LOGGER.warning(
                    "phone endpoint %s returned HTTP %s",
                    endpoint.name,
                    status_code,
                )
            return PhoneDeliveryResult(endpoint, ok=ok, status_code=status_code)
        except (OSError, URLError) as exc:
            LOGGER.warning("phone endpoint %s delivery failed: %s", endpoint.name, exc)
            return PhoneDeliveryResult(endpoint, ok=False, error=str(exc))


class CompositePhoneManager:
    def __init__(self, managers: list[object] | None = None) -> None:
        self.managers = managers or []

    def add_manager(self, manager: object) -> None:
        self.managers.append(manager)

    def broadcast(self, snapshot: TrunkSnapshot) -> list[PhoneDeliveryResult]:
        results: list[PhoneDeliveryResult] = []
        for manager in self.managers:
            broadcast = getattr(manager, "broadcast")
            results.extend(broadcast(snapshot))
        return results


def load_phone_endpoints(path: str) -> list[PhoneEndpoint]:
    with open(path, "r", encoding="utf-8") as file:
        raw = json.load(file)
    endpoints = raw.get("phones", raw if isinstance(raw, list) else [])
    return [
        PhoneEndpoint(
            name=str(item.get("name") or item.get("url")),
            url=str(item["url"]),
            method=str(item.get("method", "POST")),
            timeout=float(item.get("timeout", 3.0)),
            enabled=bool(item.get("enabled", True)),
        )
        for item in endpoints
    ]


def _format_url(url: str, payload: dict[str, Any]) -> str:
    try:
        return url.format(**_compact_payload(payload))
    except KeyError:
        return url


def _compact_payload(payload: dict[str, Any]) -> dict[str, str]:
    return {
        "trunk_id": str(payload.get("trunk_id", "")),
        "status": str(payload.get("status", "")),
        "active_call_count": str(payload.get("active_call_count", "")),
        "monitor_cross_ref_id": str(payload.get("monitor_cross_ref_id") or ""),
        "last_event": str(payload.get("last_event") or ""),
        "updated_at": str(payload.get("updated_at", "")),
    }
