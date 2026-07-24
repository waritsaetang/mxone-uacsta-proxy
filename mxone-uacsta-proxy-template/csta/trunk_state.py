from __future__ import annotations

from dataclasses import dataclass, field
from time import time
from typing import Any

from .csta_parser import ParsedMessage


ACTIVE_EVENTS = {
    "DeliveredEvent",
    "EstablishedEvent",
    "HeldEvent",
    "NetworkReachedEvent",
    "OfferedEvent",
    "OriginatedEvent",
    "QueuedEvent",
    "RetrievedEvent",
    "ServiceInitiatedEvent",
    "TransferredEvent",
}
CLEAR_EVENTS = {"CallClearedEvent", "ConnectionClearedEvent"}
FAILED_EVENTS = {"FailedEvent"}
OUT_OF_SERVICE_EVENTS = {"OutOfServiceEvent"}
BACK_IN_SERVICE_EVENTS = {"BackInServiceEvent"}
DISCONNECTED_LOCAL_STATES = {"null", "disconnected", "idle"}


@dataclass(frozen=True)
class TrunkCall:
    call_id: str
    state: str
    local_connection_info: str | None = None
    calling_device: str | None = None
    called_device: str | None = None
    network_interface: str | None = None
    cause: str | None = None
    last_event: str = ""
    updated_at: float = field(default_factory=time)


@dataclass(frozen=True)
class TrunkSnapshot:
    trunk_id: str
    status: str
    calls: tuple[TrunkCall, ...] = ()
    monitor_cross_ref_id: str | None = None
    last_event: str | None = None
    updated_at: float = field(default_factory=time)
    raw_fields: dict[str, Any] = field(default_factory=dict)

    @property
    def active_call_count(self) -> int:
        return len(self.calls)

    def as_dict(self) -> dict[str, Any]:
        return {
            "trunk_id": self.trunk_id,
            "status": self.status,
            "active_call_count": self.active_call_count,
            "monitor_cross_ref_id": self.monitor_cross_ref_id,
            "last_event": self.last_event,
            "updated_at": self.updated_at,
            "calls": [
                {
                    "call_id": call.call_id,
                    "state": call.state,
                    "local_connection_info": call.local_connection_info,
                    "calling_device": call.calling_device,
                    "called_device": call.called_device,
                    "network_interface": call.network_interface,
                    "cause": call.cause,
                    "last_event": call.last_event,
                    "updated_at": call.updated_at,
                }
                for call in self.calls
            ],
        }


class TrunkStateManager:
    """Maintain current trunk state from parsed MX-ONE CSTA events."""

    def __init__(self, trunk_id: str) -> None:
        self.trunk_id = trunk_id
        self.monitor_cross_ref_id: str | None = None
        self._calls: dict[str, TrunkCall] = {}
        self._status = "unknown"
        self._last_event: str | None = None

    @property
    def snapshot(self) -> TrunkSnapshot:
        return self._snapshot(raw_fields={})

    def update(self, message: ParsedMessage) -> TrunkSnapshot | None:
        if message.name == "MonitorStartResponse":
            self.monitor_cross_ref_id = _first(message.fields.get("monitorCrossRefID"))
            self._status = "idle"
            self._last_event = message.name
            return self._snapshot(message.fields)

        if message.name == "SnapshotDeviceResponse":
            self._apply_snapshot(message)
            self._last_event = message.name
            return self._snapshot(message.fields)

        if not message.is_event:
            return None

        self._last_event = message.name
        if message.name in OUT_OF_SERVICE_EVENTS:
            self._status = "out_of_service"
            return self._snapshot(message.fields)
        if message.name in BACK_IN_SERVICE_EVENTS:
            self._status = "idle" if not self._calls else "busy"
            return self._snapshot(message.fields)
        if message.name in CLEAR_EVENTS:
            self._clear_call(message)
            self._status = "idle" if not self._calls else "busy"
            return self._snapshot(message.fields)
        if _local_connection_is_disconnected(message):
            self._clear_call(message)
            self._status = "idle" if not self._calls else "busy"
            return self._snapshot(message.fields)
        if message.name in FAILED_EVENTS:
            self._upsert_call(message, "failed")
            self._status = "failed"
            return self._snapshot(message.fields)
        if message.name in ACTIVE_EVENTS:
            self._upsert_call(message, _state_for_event(message))
            self._status = "busy"
            return self._snapshot(message.fields)

        return self._snapshot(message.fields)

    def _apply_snapshot(self, message: ParsedMessage) -> None:
        call_ids = _as_list(message.fields.get("callID"))
        if not call_ids:
            self._calls.clear()
            self._status = "idle"
            return
        for call_id in call_ids:
            self._calls[call_id] = TrunkCall(
                call_id=call_id,
                state=_state_for_event(message),
                local_connection_info=_first(message.fields.get("localConnectionInfo")),
                calling_device=_first(message.fields.get("callingDevice"))
                or _first(message.fields.get("associatedCallingDevice")),
                called_device=_first(message.fields.get("calledDevice"))
                or _first(message.fields.get("associatedCalledDevice")),
                network_interface=_first(message.fields.get("networkInterfaceUsed")),
                cause=_first(message.fields.get("cause")),
                last_event=message.name,
            )
        self._status = "busy" if self._calls else "idle"

    def _upsert_call(self, message: ParsedMessage, state: str) -> None:
        call_id = _call_id(message)
        self._calls[call_id] = TrunkCall(
            call_id=call_id,
            state=state,
            local_connection_info=_first(message.fields.get("localConnectionInfo")),
            calling_device=_first(message.fields.get("callingDevice"))
            or _first(message.fields.get("associatedCallingDevice")),
            called_device=_first(message.fields.get("calledDevice"))
            or _first(message.fields.get("associatedCalledDevice")),
            network_interface=_first(message.fields.get("networkInterfaceUsed")),
            cause=_first(message.fields.get("cause")),
            last_event=message.name,
        )

    def _clear_call(self, message: ParsedMessage) -> None:
        call_ids = _as_list(message.fields.get("callID"))
        if not call_ids:
            self._calls.clear()
            return
        for call_id in call_ids:
            self._calls.pop(call_id, None)
        if _local_connection_is_disconnected(message):
            self._calls.clear()

    def _snapshot(self, raw_fields: dict[str, Any]) -> TrunkSnapshot:
        return TrunkSnapshot(
            trunk_id=self.trunk_id,
            status=self._status,
            calls=tuple(sorted(self._calls.values(), key=lambda call: call.call_id)),
            monitor_cross_ref_id=self.monitor_cross_ref_id,
            last_event=self._last_event,
            raw_fields=dict(raw_fields),
        )


def _state_for_event(message: ParsedMessage) -> str:
    local_state = _first(message.fields.get("localConnectionInfo"))
    if local_state:
        return local_state
    return {
        "DeliveredEvent": "alerting",
        "EstablishedEvent": "connected",
        "HeldEvent": "held",
        "NetworkReachedEvent": "network_reached",
        "OfferedEvent": "offered",
        "OriginatedEvent": "originated",
        "QueuedEvent": "queued",
        "RetrievedEvent": "connected",
        "ServiceInitiatedEvent": "initiated",
        "TransferredEvent": "transferred",
    }.get(message.name, "active")


def _call_id(message: ParsedMessage) -> str:
    return _first(message.fields.get("callID")) or f"{message.name}:{message.invoke_id}"


def _local_connection_is_disconnected(message: ParsedMessage) -> bool:
    local_state = _first(message.fields.get("localConnectionInfo"))
    return local_state is not None and local_state.strip().lower() in DISCONNECTED_LOCAL_STATES


def _first(value: Any) -> str | None:
    if isinstance(value, list):
        return str(value[0]) if value else None
    return str(value) if value is not None else None


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]
