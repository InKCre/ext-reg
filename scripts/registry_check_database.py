"""Select the PostgreSQL instance for Registry acceptance checks."""

import os
import secrets
import shutil
import signal
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import psycopg


@contextmanager
def check_database_url() -> Iterator[str]:
    explicit_url = os.environ.get("REGISTRY_TEST_DATABASE_URL")
    if explicit_url is not None:
        if not explicit_url.strip():
            raise SystemExit(
                "REGISTRY_TEST_DATABASE_URL must identify a fresh disposable instance."
            )
        yield explicit_url
        return

    postgres_path = shutil.which("postgres")
    postgres = Path(postgres_path).resolve() if postgres_path else None
    if postgres is None or not postgres.with_name("initdb").is_file():
        raise SystemExit(
            "Registry checks need PostgreSQL server binaries on PATH (postgres and initdb). "
            "See docs/40-deployment/local-development.md#验证."
        )
    with TemporaryDirectory(prefix="inkcre-registry-check-") as directory, patch.dict(os.environ):
        # libpq accepts inherited endpoint overrides such as PGHOSTADDR.
        for name in tuple(os.environ):
            if name.startswith("PG"):
                del os.environ[name]

        root = Path(directory).resolve()
        data = root / "data"
        password = secrets.token_urlsafe(32)
        password_file = root / "password"
        password_file.write_text(password + "\n", encoding="utf-8")
        subprocess.run(
            [
                postgres.with_name("initdb"),
                "-D",
                data,
                "--encoding=UTF8",
                "--locale=C",
                "--username=registry",
                "--auth=scram-sha-256",
                f"--pwfile={password_file}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        password_file.unlink()

        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        url = f"postgres://registry:{password}@127.0.0.1:{port}/postgres?sslmode=disable"
        log = root / "postgres.log"
        with (
            log.open("w") as output,
            subprocess.Popen(
                [postgres, "-D", data, "-h", "127.0.0.1", "-p", str(port), "-k", ""],
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            ) as server,
        ):
            try:
                deadline = time.monotonic() + 15
                while server.poll() is None and time.monotonic() < deadline:
                    try:
                        with psycopg.connect(url, connect_timeout=2) as connection:
                            if connection.execute("SHOW data_directory").fetchone() != (str(data),):
                                raise SystemExit("The local test port belongs to another instance.")
                        break
                    except psycopg.OperationalError:
                        time.sleep(0.05)
                else:
                    raise SystemExit(f"Temporary PostgreSQL failed to start:\n{log.read_text()}")

                print(
                    f"Registry acceptance is using temporary PostgreSQL on 127.0.0.1:{port}.",
                    flush=True,
                )
                yield url
            finally:
                # PostgreSQL uses SIGINT for fast shutdown, including open sessions.
                server.send_signal(signal.SIGINT)
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.send_signal(signal.SIGQUIT)
                    server.wait()
