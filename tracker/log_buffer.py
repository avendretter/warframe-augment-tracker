"""In-memory circular log buffer — captured from tracker.* loggers.

Exposed via /api/debug so the debug page can show live WS + REST logs.
"""

import logging
import threading
import time
from collections import deque

_entries: deque = deque(maxlen=300)
_lock = threading.Lock()


class _MemoryHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        entry = {
            "ts": record.created,
            "level": record.levelname,
            "source": record.name.replace("tracker.", ""),
            "msg": record.getMessage(),
        }
        with _lock:
            _entries.appendleft(entry)


def setup() -> None:
    handler = _MemoryHandler()
    handler.setLevel(logging.DEBUG)
    logging.getLogger("tracker").addHandler(handler)


def get_entries() -> list:
    with _lock:
        return list(_entries)
