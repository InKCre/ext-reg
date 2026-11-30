"""Run the Web Host against a disposable candidate Registry serving a real MF Release."""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from verify_registry_peer import (
    archive_registry,
    grant_publisher,
    output,
    start_registry,
    wait_for,
)


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def forward_registry(
    stack: ExitStack, docker_endpoint: str, local_port: int, container: str
) -> None:
    endpoint = urlsplit(docker_endpoint)
    remote_port = int(output("docker", "port", container, "8000/tcp").rsplit(":", 1)[1])
    ssh = [
        "ssh",
        "-NT",
        "-o",
        "BatchMode=yes",
        "-o",
        "ExitOnForwardFailure=yes",
        "-L",
        f"127.0.0.1:{local_port}:127.0.0.1:{remote_port}",
    ]
    if endpoint.port is not None:
        ssh.extend(("-p", str(endpoint.port)))
    if endpoint.username is not None:
        ssh.extend(("-l", endpoint.username))
    if not endpoint.hostname or endpoint.hostname.startswith("-"):
        raise RuntimeError("Docker SSH context must identify a host")
    tunnel = stack.enter_context(subprocess.Popen([*ssh, endpoint.hostname]))
    stack.callback(tunnel.terminate)


def verify(web: Path, candidate_arguments: list[str]) -> None:
    package = web / "package.json"
    if not package.is_file() or "test:e2e:registry" not in json.loads(package.read_text()).get(
        "scripts", {}
    ):
        raise RuntimeError(f"Select an impl-ts worktree with test:e2e:registry: {web}")
    endpoint = None if os.environ.get("DOCKER_CONTEXT") else os.environ.get("DOCKER_HOST")
    endpoint = endpoint or output(
        "docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"
    )
    remote = endpoint.startswith("ssh://")
    if not remote and not endpoint.startswith(("unix://", "npipe://")):
        raise RuntimeError(
            "Browser verification requires a local or SSH Docker context with loopback access"
        )
    port = available_port()
    origin = f"http://127.0.0.1:{port}"
    binding = "127.0.0.1::8000" if remote else f"127.0.0.1:{port}:8000"
    with TemporaryDirectory(prefix="inkcre-registry-browser-") as directory, ExitStack() as stack:
        scratch = Path(directory)
        registry_source = scratch / "registry"
        revision = archive_registry(registry_source)
        container, image, _, _ = start_registry(
            scratch,
            registry_source,
            revision,
            stack,
            public_origin=origin,
            binding=("--publish", binding),
        )
        if remote:
            forward_registry(stack, endpoint, port, container)
        live = wait_for(
            sys.executable,
            "-c",
            "from urllib.request import urlopen; import sys; "
            "print(urlopen(sys.argv[1], timeout=3).read().decode())",
            f"{origin}/livez",
            label="Candidate Registry browser origin",
        )
        if json.loads(live).get("revision") != revision:
            raise RuntimeError("Browser origin does not reach the candidate Registry revision")
        token = grant_publisher(container, "disposable browser acceptance")
        print(
            json.dumps({"registry_image": image, "registry_source_revision": revision}), flush=True
        )
        subprocess.run(
            ["pnpm", "test:e2e:registry", *candidate_arguments],
            env={
                **os.environ,
                "INKCRE_E2E_REGISTRY_ORIGIN": origin,
                "INKCRE_E2E_REGISTRY_TOKEN": token,
            },
            cwd=web,
            check=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("web_worktree", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("core_worktree", type=Path, nargs="?")
    source.add_argument("--core-receipt", type=Path)
    args = parser.parse_args()
    if args.core_receipt and not args.core_receipt.is_file():
        parser.error(f"Core receipt does not exist: {args.core_receipt}")
    if args.core_worktree and not (args.core_worktree / "pyproject.toml").is_file():
        parser.error(f"Select an impl-py worktree: {args.core_worktree}")
    candidate = (
        ["--core-receipt", str(args.core_receipt.resolve())]
        if args.core_receipt
        else [str(args.core_worktree.resolve())]
    )
    verify(args.web_worktree.resolve(), candidate)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    main()
