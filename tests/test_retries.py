# SPDX-FileCopyrightText: Copyright (C) 2025-2026 Fabrício Barros Cabral
# SPDX-License-Identifier: MIT
import itertools
import random
import threading
from concurrent.futures import ThreadPoolExecutor

from fake_https_server.retries import SyncRetries


def test_sync_retries_consumes_exactly_its_total_across_threads() -> None:
    total = random.randint(50, 200)
    retries = SyncRetries(total, itertools.count(), threading.Lock())
    with ThreadPoolExecutor(random.randint(8, 16)) as pool:
        consumed = list(
            pool.map(
                lambda _: retries.consume(),
                range(total + random.randint(50, 200)),
                timeout=30,
            )
        )
    assert consumed.count(True) == total, (
        "Sync retries consumed a different number of retries than its total"
    )
