# SPDX-FileCopyrightText: Copyright (C) 2025-2026 Fabrício Barros Cabral
# SPDX-License-Identifier: MIT

import http.client
import random
import ssl
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest

from fake_https_server.request import ContentGet
from fake_https_server.server import (
    Daemonized,
    FakeHttpServer,
    FakeHttpsServer,
    Logged,
)


def test_fake_http_server() -> None:
    msg = "It works"
    server = Daemonized(FakeHttpServer(ContentGet(msg)))
    server.start()
    client = http.client.HTTPConnection("localhost", server.port())
    client.request("GET", "/")
    response = client.getresponse()
    content = response.read().decode()
    server.stop()
    assert content == msg


def test_fake_https_server() -> None:
    ca_file = Path(__file__).parent.parent / "certificates" / "ca.crt"
    msg = "It works!"
    server = Daemonized(FakeHttpsServer(ContentGet(msg)))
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
    assert content == msg


def test_logged_http_server_announces_http_url(
    capsys: pytest.CaptureFixture[str],
) -> None:
    server = Logged(Daemonized(FakeHttpServer(ContentGet("Olá, mundo"))))
    server.start()
    server.stop()
    assert f"http://localhost:{server.port()}" in capsys.readouterr().err, (
        "Logged HTTP server announced a URL that is not http"
    )


def test_fake_http_servers_answer_from_many_threads_at_once() -> None:
    def fetch(text: str) -> str:
        server = Daemonized(FakeHttpServer(ContentGet(text)))
        server.start()
        client = http.client.HTTPConnection(
            "localhost", server.port(), timeout=5
        )
        client.request("GET", "/")
        content = client.getresponse().read().decode()
        client.close()
        server.stop()
        return content

    texts = [f"Página {uuid4()}" for _ in range(random.randint(16, 32))]
    with ThreadPoolExecutor(len(texts)) as pool:
        contents = list(pool.map(fetch, texts, timeout=30))
    assert contents == texts, "Concurrent HTTP servers mixed up their answers"


def test_fake_https_servers_answer_from_many_threads_at_once() -> None:
    ca_file = Path(__file__).parent.parent / "certificates" / "ca.crt"

    def fetch(text: str) -> str:
        server = Daemonized(FakeHttpsServer(ContentGet(text)))
        server.start()
        client = http.client.HTTPSConnection(
            "localhost",
            server.port(),
            timeout=5,
            context=ssl.create_default_context(cafile=ca_file),
        )
        client.request("GET", "/")
        content = client.getresponse().read().decode()
        client.close()
        server.stop()
        return content

    texts = [f"Segredo {uuid4()}" for _ in range(random.randint(16, 32))]
    with ThreadPoolExecutor(len(texts)) as pool:
        contents = list(pool.map(fetch, texts, timeout=30))
    assert contents == texts, "Concurrent HTTPS servers mixed up their answers"


def test_fake_http_server_answers_many_clients_at_once() -> None:
    text = f"Compartilhado {uuid4()}"
    server = Daemonized(FakeHttpServer(ContentGet(text)))
    server.start()

    def fetch(_: int) -> str:
        client = http.client.HTTPConnection(
            "localhost", server.port(), timeout=5
        )
        client.request("GET", "/")
        content = client.getresponse().read().decode()
        client.close()
        return content

    total = random.randint(16, 32)
    with ThreadPoolExecutor(total) as pool:
        contents = list(pool.map(fetch, range(total), timeout=30))
    server.stop()
    assert contents == [text] * total, (
        "HTTP server failed to answer concurrent clients"
    )


def test_fake_https_server_answers_many_clients_at_once() -> None:
    ca_file = Path(__file__).parent.parent / "certificates" / "ca.crt"
    text = f"Sigiloso {uuid4()}"
    server = Daemonized(FakeHttpsServer(ContentGet(text)))
    server.start()

    def fetch(_: int) -> str:
        client = http.client.HTTPSConnection(
            "localhost",
            server.port(),
            timeout=5,
            context=ssl.create_default_context(cafile=ca_file),
        )
        client.request("GET", "/")
        content = client.getresponse().read().decode()
        client.close()
        return content

    total = random.randint(16, 32)
    with ThreadPoolExecutor(total) as pool:
        contents = list(pool.map(fetch, range(total), timeout=30))
    server.stop()
    assert contents == [text] * total, (
        "HTTPS server failed to answer concurrent clients"
    )


def test_fake_http_servers_listen_at_browser_safe_ports_by_default() -> None:
    def port(text: str) -> int:
        server = Daemonized(FakeHttpServer(ContentGet(text)))
        server.start()
        server.stop()
        return server.port()

    ports = [port(f"Porta {uuid4()}") for _ in range(random.randint(8, 16))]
    assert all(num in range(10081, 32768) for num in ports), (
        "HTTP server listened at a port browsers refuse to open"
    )


def test_fake_https_servers_listen_at_browser_safe_ports_by_default() -> None:
    def port(text: str) -> int:
        server = Daemonized(FakeHttpsServer(ContentGet(text)))
        server.start()
        server.stop()
        return server.port()

    ports = [port(f"Cadeado {uuid4()}") for _ in range(random.randint(8, 16))]
    assert all(num in range(10081, 32768) for num in ports), (
        "HTTPS server listened at a port browsers refuse to open"
    )
