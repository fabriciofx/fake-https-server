# SPDX-FileCopyrightText: Copyright (C) 2025-2026 Fabrício Barros Cabral
# SPDX-License-Identifier: MIT
import http.client
import itertools
import random
import ssl
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from fake_https_server.request import (
    ContentGet,
    ContentPost,
    Fail,
    FileContentGet,
)
from fake_https_server.retries import SyncRetries
from fake_https_server.server import Daemonized, FakeHttpServer, FakeHttpsServer


def test_file_content_get() -> None:
    ca_file = Path(__file__).parent.parent / "certificates" / "ca.crt"
    content_file = Path(__file__).parent / "contents" / "hello-world.txt"
    server = Daemonized(FakeHttpsServer(FileContentGet(content_file)))
    server.start()
    client = http.client.HTTPSConnection(
        "localhost",
        server.port(),
        context=ssl.create_default_context(cafile=ca_file),
    )
    client.request("GET", "/")
    response = client.getresponse()
    content = response.read().decode()
    server.stop()
    assert content == "Hello World!\n"


def test_large_file() -> None:
    ca_file = Path(__file__).parent.parent / "certificates" / "ca.crt"
    content_file = Path(__file__).parent / "contents" / "large.html"
    content = Path(content_file).read_text(encoding="utf-8")
    server = Daemonized(FakeHttpsServer(FileContentGet(content_file)))
    server.start()
    client = http.client.HTTPSConnection(
        "localhost",
        server.port(),
        context=ssl.create_default_context(cafile=ca_file),
    )
    client.request("GET", "/")
    response = client.getresponse()
    html = response.read().decode()
    server.stop()
    assert content == html


def test_fail() -> None:
    retries = 1
    msg = "It works!"
    server = Daemonized(
        FakeHttpServer(
            Fail(
                ContentGet(msg),
                SyncRetries(retries, itertools.count(), threading.Lock()),
            )
        )
    )
    server.start()
    try:
        client = http.client.HTTPConnection("localhost", server.port())
        client.request("GET", "/")
        response = client.getresponse()
    except Exception:
        client = http.client.HTTPConnection("localhost", server.port())
        client.request("GET", "/")
        response = client.getresponse()
    assert response.read().decode() == msg
    server.stop()


def test_content_post() -> None:
    ca_file = Path(__file__).parent.parent / "certificates" / "ca.crt"
    msg = "Hello World!"
    server = Daemonized(FakeHttpsServer(ContentPost(msg)))
    server.start()
    client = http.client.HTTPSConnection(
        "localhost",
        server.port(),
        context=ssl.create_default_context(cafile=ca_file),
    )
    client.request("POST", "/")
    response = client.getresponse()
    content = response.read().decode()
    server.stop()
    assert content == msg


def test_fail_drops_exactly_its_retries_among_concurrent_clients() -> None:
    text = f"Resposta {uuid4()}"
    retries = random.randint(3, 8)
    total = random.randint(16, 32)
    server = Daemonized(
        FakeHttpServer(
            Fail(
                ContentGet(text),
                SyncRetries(retries, itertools.count(), threading.Lock()),
            )
        )
    )
    server.start()

    def fetch(_: int) -> str:
        client = http.client.HTTPConnection(
            "localhost", server.port(), timeout=5
        )
        try:
            client.request("GET", "/")
            return client.getresponse().read().decode()
        except ConnectionError:
            return ""
        finally:
            client.close()

    with ThreadPoolExecutor(total) as pool:
        contents = list(pool.map(fetch, range(total), timeout=30))
    server.stop()
    assert contents.count(text) == total - retries, (
        "Fail dropped a different number of concurrent requests than its retries"
    )
