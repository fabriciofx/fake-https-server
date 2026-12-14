# SPDX-FileCopyrightText: Copyright (C) 2025-2026 Fabrício Barros Cabral
# SPDX-License-Identifier: MIT
import threading
from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import final


class Retries(ABC):
    """Retries of a request.

    +--------------------------------------------------------+
    | A limited number of retries that are consumed one at a |
    | time, telling whether each one was still available.    |
    +--------------------------------------------------------+
    """

    @abstractmethod
    def consume(self) -> bool:
        pass


@final
class SyncRetries(Retries):
    """Retries shared by threads.

    +----------------------------------------------------------+
    | Retries numbered by an injected counter guarded by a     |
    | lock, so concurrent threads never consume the same retry |
    | nor more retries than its total.                         |
    +----------------------------------------------------------+
    """

    def __init__(
        self, total: int, count: Iterator[int], lock: threading.Lock
    ) -> None:
        self.__total = total
        self.__count = count
        self.__lock = lock

    def consume(self) -> bool:
        with self.__lock:
            return next(self.__count) < self.__total
