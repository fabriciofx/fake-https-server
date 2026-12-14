# Fake Https Server

## Introduction

Fake Https Server is a package to create auto assigned HTTPS and HTTP servers to
use with tests. Useful to tests web scrapers and https or https clients.

## How create auto assigned certificates

Follow the [SSL server and client recipe](docs/ssl-server-client-recipe.md)
([Portuguese version](docs/receita-servidor-cliente-ssl.md)).

## Requirements

- Python 3.11 or newer.

## How to use

Install it using `pip` command:

```bash
pip install fake_https_server
```

in your project folder.

## Usage

First, generate the server and CA certificates following the recipe above.
Then, compose a `Request` (what the server answers) with a `Server` (how it
listens). All examples below assume the `certificates` folder is in the
current working directory.

### Fake HTTP Server

```python
import http.client

from fake_https_server.request import ContentGet
from fake_https_server.server import Daemonized, FakeHttpServer

server = Daemonized(FakeHttpServer(ContentGet("It works!")))
server.start()
client = http.client.HTTPConnection("localhost", server.port())
client.request("GET", "/")
content = client.getresponse().read().decode()
server.stop()
```

### Fake HTTPS Server

```python
import http.client
import ssl

from fake_https_server.request import ContentGet
from fake_https_server.server import Daemonized, FakeHttpsServer

server = Daemonized(FakeHttpsServer(ContentGet("It works!")))
server.start()
client = http.client.HTTPSConnection(
    "localhost",
    server.port(),
    context=ssl.create_default_context(cafile="certificates/ca.crt"),
)
client.request("GET", "/")
content = client.getresponse().read().decode()
server.stop()
```

## Concurrency

Fake Https Server is thread-safe:

- Many servers can be created, started and stopped at the same time from
  different threads, each one on its own random free port.
- A single server answers many clients at the same time, handling each
  connection in its own thread.
- The requests of the package (`ContentGet`, `ContentPost`, `FileContentGet`
  and `Fail` with `SyncRetries`) are safe to share among those threads. A
  custom `Request` or `Retries` must be thread-safe too.

Each server accepts up to 128 simultaneous pending connections, that is,
connections waiting to be accepted by the server. Connections beyond this
limit may be refused or reset by the operating system. The operating system
may also lower this limit (see `kern.ipc.somaxconn` on macOS and
`net.core.somaxconn` on Linux).

## API

The package has three modules: `fake_https_server.request`, with the answers
a server gives, `fake_https_server.retries`, with the retries used by
`Fail`, and `fake_https_server.server`, with the servers themselves.

### Requests

#### `Request`

Abstract answer to an HTTP request. Implement it to create custom answers.

| Method | Description |
| ------ | ----------- |
| `action(handler)` | Writes the answer through `handler` |

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `handler` | `BaseHTTPRequestHandler` | Handler of the current request |

```python
from http.server import BaseHTTPRequestHandler

from fake_https_server.request import Request


class NotFound(Request):
    def action(self, handler: BaseHTTPRequestHandler) -> None:
        handler.send_response(404)
        handler.end_headers()
```

#### `ContentGet`

Answers a `GET` request with status `200`, content type `text/html` and the
given text as body.

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `content` | `str` | Text sent as the response body |

```python
from fake_https_server.request import ContentGet
from fake_https_server.server import Daemonized, FakeHttpServer

server = Daemonized(FakeHttpServer(ContentGet("<h1>Hello</h1>")))
```

#### `ContentPost`

Answers a `POST` request with status `200`, content type `text/html` and the
given text as body. The request body is ignored.

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `content` | `str` | Text sent as the response body |

```python
import http.client

from fake_https_server.request import ContentPost
from fake_https_server.server import Daemonized, FakeHttpServer

server = Daemonized(FakeHttpServer(ContentPost('{"id": 7}')))
server.start()
client = http.client.HTTPConnection("localhost", server.port())
client.request("POST", "/users", body='{"name": "Ana"}')
content = client.getresponse().read().decode()
server.stop()
```

#### `FileContentGet`

Answers a request with status `200`, content type `text/html; charset=utf8`
and the bytes of a file as body. The file is read on every request.

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `filename` | `str \| Path` | Path of the file sent as the response body |

```python
from pathlib import Path

from fake_https_server.request import FileContentGet
from fake_https_server.server import Daemonized, FakeHttpServer

page = Path("tests/contents/large.html")
server = Daemonized(FakeHttpServer(FileContentGet(page)))
```

#### `Fail`

Decorator that closes the connection, without any answer, while any retry is
left, and then delegates to the decorated request. Useful to test clients
that retry. It is safe to share among the threads of the server.

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `request` | `Request` | Request answered after the failures |
| `retries` | `Retries` | Number of requests that fail before answering |

```python
import itertools
import threading

from fake_https_server.request import ContentGet, Fail
from fake_https_server.retries import SyncRetries
from fake_https_server.server import Daemonized, FakeHttpServer

server = Daemonized(
    FakeHttpServer(
        Fail(
            ContentGet("Finally"),
            SyncRetries(3, itertools.count(), threading.Lock()),
        )
    )
)
```

### Retries

#### `Retries`

Abstract limited number of retries, consumed one at a time.

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `consume()` | `bool` | Consumes one retry, `True` while any was left |

```python
from fake_https_server.retries import Retries


class Never(Retries):
    def consume(self) -> bool:
        return False
```

#### `SyncRetries`

Retries numbered by an injected counter guarded by a lock, so concurrent
threads never consume more retries than its total.

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `total` | `int` | Number of `consume()` calls that return `True` |
| `count` | `Iterator[int]` | Counter from zero, like `itertools.count()` |
| `lock` | `threading.Lock` | Lock that guards the counter |

```python
import itertools
import threading

from fake_https_server.retries import SyncRetries

retries = SyncRetries(2, itertools.count(), threading.Lock())
consumed = [retries.consume() for _ in range(3)]
```

### Servers

#### `Server`

Abstract server. Every server below implements these methods.

| Method | Returns | Description |
| ------ | ------- | ----------- |
| `start()` | `None` | Starts serving requests |
| `stop()` | `None` | Stops serving requests and closes the socket |
| `host()` | `str` | Host the server listens at |
| `port()` | `int` | Port the server listens at |
| `protocol()` | `str` | Protocol name, `http` or `https` |

```python
from fake_https_server.server import Server


def url(server: Server) -> str:
    return f"{server.protocol()}://{server.host()}:{server.port()}"
```

#### `FakeHttpServer`

HTTP server that answers every `GET` and `POST` request with the given
request. The socket is bound on construction and `start()` blocks until
`stop()` is called, so wrap it with `Daemonized` to run it in background.

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `request` | `Request` | | Answer to every request |
| `host` | `str` | `"localhost"` | Host to listen at |
| `port` | `Port` | `SafePort()` | Port to listen at, from `random-port` |

```python
from random_port import TcpPort

from fake_https_server.request import ContentGet
from fake_https_server.server import Daemonized, FakeHttpServer

server = Daemonized(
    FakeHttpServer(ContentGet("Fixed"), "127.0.0.1", TcpPort(8081))
)
```

#### `FakeHttpsServer`

HTTPS server that answers every `GET` and `POST` request with the given
request, using TLS with the given certificates. The socket is bound on
construction and `start()` blocks until `stop()` is called, so wrap it with
`Daemonized` to run it in background.

| Parameter | Type | Default | Description |
| --------- | ---- | ------- | ----------- |
| `request` | `Request` | | Answer to every request |
| `host` | `str` | `"localhost"` | Host to listen at |
| `port` | `Port` | `SafePort()` | Port to listen at, from `random-port` |
| `cert_file` | `str \| Path` | `"certificates/server.crt"` | Certificate |
| `key_file` | `str \| Path` | `"certificates/server.key"` | Private key |
| `ca_file` | `str \| Path` | `"certificates/ca.crt"` | CA certificate |

The `cert_file`, `key_file` and `ca_file` parameters are keyword only.

```python
from fake_https_server.request import ContentGet
from fake_https_server.server import Daemonized, FakeHttpsServer

server = Daemonized(
    FakeHttpsServer(
        ContentGet("Secure"),
        cert_file="certificates/server.crt",
        key_file="certificates/server.key",
        ca_file="certificates/ca.crt",
    )
)
```

#### `Daemonized`

Decorator that runs `start()` of the decorated server in a daemon thread, so
it returns immediately. `stop()` stops the server and waits for the thread.

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `server` | `Server` | Server to run in background |

```python
from fake_https_server.request import ContentGet
from fake_https_server.server import Daemonized, FakeHttpServer

server = Daemonized(FakeHttpServer(ContentGet("Background")))
server.start()
server.stop()
```

#### `Logged`

Decorator that prints to `stderr` when the decorated server starts and stops.

| Parameter | Type | Description |
| --------- | ---- | ----------- |
| `server` | `Server` | Server whose start and stop are logged |

```python
from fake_https_server.request import ContentGet
from fake_https_server.server import Daemonized, FakeHttpServer, Logged

server = Logged(Daemonized(FakeHttpServer(ContentGet("Logged"))))
server.start()
server.stop()
```

## License

The MIT License (MIT)

Copyright (C) 2025-2026 Fabrício Barros Cabral

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included
in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NON-INFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
