# SPDX-FileCopyrightText: Copyright (C) 2025-2026 Fabrício Barros Cabral
# SPDX-License-Identifier: MIT
import ssl
import sys
import threading
from abc import ABC, abstractmethod
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

from random_port import Port, RandomTcpPort

from fake_https_server.request import Request


class Server(ABC):
    @abstractmethod
    def start(self) -> None:
        pass

    @abstractmethod
    def stop(self) -> None:
        pass

    @abstractmethod
    def host(self) -> str:
        pass

    @abstractmethod
    def port(self) -> int:
        pass

    @abstractmethod
    def protocol(self) -> str:
        pass


class RequestHttpServer(ThreadingHTTPServer):
    request_queue_size = 128
    request: Request


class RequestHttpsServer(ThreadingHTTPServer):
    request_queue_size = 128
    request: Request


class HandlerWrapper(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_GET(self) -> None:
        server = cast("RequestHttpServer", self.server)
        server.request.action(self)

    def do_POST(self) -> None:
        server = cast("RequestHttpServer", self.server)
        server.request.action(self)


class FakeHttpServer(Server):
    def __init__(
        self,
        request: Request,
        host: str = "localhost",
        port: Port = RandomTcpPort(),
    ) -> None:
        self.__host = host
        self.__port = port.value()
        self.__httpd = RequestHttpServer(
            (self.__host, self.__port), HandlerWrapper
        )
        self.__httpd.request = request

    def start(self) -> None:
        try:
            self.__httpd.serve_forever()
        except Exception:
            self.stop()

    def stop(self) -> None:
        self.__httpd.shutdown()
        self.__httpd.server_close()

    def host(self) -> str:
        return self.__host

    def port(self) -> int:
        return self.__port

    def protocol(self) -> str:
        return "http"


class FakeHttpsServer(Server):
    def __init__(
        self,
        request: Request,
        host: str = "localhost",
        port: Port = RandomTcpPort(),
        *,
        cert_file: Path | str = "certificates/server.crt",
        key_file: Path | str = "certificates/server.key",
        ca_file: Path | str = "certificates/ca.crt",
    ) -> None:
        self.__host = host
        self.__port = port.value()
        cert_file = str(Path(cert_file).resolve())
        key_file = str(Path(key_file).resolve())
        ca_file = str(Path(ca_file).resolve())
        self.__httpsd = RequestHttpsServer(
            (self.__host, self.__port), HandlerWrapper
        )
        self.__httpsd.request = request
        sslctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        sslctx.load_cert_chain(certfile=cert_file, keyfile=key_file)
        sslctx.load_verify_locations(ca_file)
        self.__httpsd.socket = sslctx.wrap_socket(
            self.__httpsd.socket, server_side=True
        )

    def start(self) -> None:
        try:
            self.__httpsd.serve_forever()
        except Exception:
            self.stop()

    def stop(self) -> None:
        self.__httpsd.shutdown()
        self.__httpsd.server_close()

    def host(self) -> str:
        return self.__host

    def port(self) -> int:
        return self.__port

    def protocol(self) -> str:
        return "https"


class Logged(Server):
    def __init__(self, server: Server) -> None:
        self.__origin = server

    def start(self) -> None:
        host = self.__origin.host()
        port = self.__origin.port()
        print(
            f"Starting {self.protocol().upper()} server at "
            f"{self.protocol()}://{host}:{port}... ",
            end="",
            flush=True,
            file=sys.stderr,
        )
        self.__origin.start()
        print("done.", flush=True, file=sys.stderr)

    def stop(self) -> None:
        print(
            f"Stopping {self.protocol().upper()} server... ",
            end="",
            flush=True,
            file=sys.stderr,
        )
        self.__origin.stop()
        print("done.", flush=True, file=sys.stderr)

    def host(self) -> str:
        return self.__origin.host()

    def port(self) -> int:
        return self.__origin.port()

    def protocol(self) -> str:
        return self.__origin.protocol()


class Daemon(Server):
    def __init__(self, server: Server) -> None:
        self.__origin = server
        self.__thread = threading.Thread(target=self.__origin.start)
        self.__thread.daemon = True

    def start(self) -> None:
        self.__thread.start()

    def stop(self) -> None:
        self.__origin.stop()
        self.__thread.join()

    def host(self) -> str:
        return self.__origin.host()

    def port(self) -> int:
        return self.__origin.port()

    def protocol(self) -> str:
        return self.__origin.protocol()
