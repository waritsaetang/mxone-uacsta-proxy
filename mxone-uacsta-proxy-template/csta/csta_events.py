from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable

from .csta_parser import ParsedMessage

LOGGER = logging.getLogger(__name__)
Callback = Callable[[ParsedMessage], None]


class EventDispatcher:
    def __init__(self) -> None:
        self._callbacks: dict[str, list[Callback]] = defaultdict(list)

    def on(self, event_name: str, callback: Callback) -> None:
        self._callbacks[event_name].append(callback)

    def off(self, event_name: str, callback: Callback) -> None:
        callbacks = self._callbacks.get(event_name, [])
        if callback in callbacks:
            callbacks.remove(callback)

    def dispatch(self, message: ParsedMessage) -> None:
        callbacks = [*self._callbacks.get("*", []), *self._callbacks.get(message.name, [])]
        for callback in callbacks:
            try:
                callback(message)
            except Exception:
                LOGGER.exception("event callback failed for %s", message.name)
