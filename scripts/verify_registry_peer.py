"""Publish a real wheel to a candidate Registry, then run its Python Peer consumer."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import secrets
import signal
import subprocess
import sys
import tarfile
import time
import tomllib
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
POSTGRES = (
    "pgvector/pgvector:pg17@sha256:d2ef61f42ef767baa5a1475393303cc235bcd92febd9d7014eddb48b41f3bad0"
)
MOTO = (
    "motoserver/moto:5.2.3@sha256:91fd602a21f49cf9eb82fdf474015a3c131d40104c8297ea6a2ca920708ae32c"
)
REGISTRY_ORIGIN = "http://127.0.0.1:8000"
S3_ENDPOINT = "http://artifacts:5000"
S3_BUCKET = "registry-peer-check"
REGISTRY_DB = "postgresql://postgres:fixture@postgres:5432/registry?sslmode=disable"
RESOLVER_BY_PRODUCER = {
    "capture": "extensions.capture.capture.v1",
    "local_files": "extensions.local_files.file.v2",
}


def output(*args: str, cwd: Path | None = None) -> str:
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def run(*args: str, cwd: Path | None = None, input: str | None = None) -> None:
    subprocess.run(args, cwd=cwd, input=input, text=True, check=True)


def archive(source: Path, revision: str, target: Path) -> None:
    snapshot = subprocess.check_output(("git", "archive", revision), cwd=source)
    with tarfile.open(fileobj=io.BytesIO(snapshot)) as bundle:
        bundle.extractall(target, filter="data")


def docker_environment(**values: str) -> list[str]:
    return [argument for name, value in values.items() for argument in ("--env", f"{name}={value}")]


def launch(stack: ExitStack, mode: str, *arguments: str) -> str:
    flags = ["--detach"] if mode == "run" else []
    container = output("docker", mode, *flags, *arguments)
    stack.callback(run, "docker", "rm", "--force", "--volumes", container)
    return container


def wait_for(*command: str, label: str) -> str:
    deadline = time.monotonic() + 60
    error = "probe deadline expired"
    while time.monotonic() < deadline:
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=15, check=False
            )
        except subprocess.TimeoutExpired:
            error = "probe timed out"
        else:
            if result.returncode == 0:
                return result.stdout.strip()
            error = result.stderr.strip()
        time.sleep(1)
    raise RuntimeError(f"{label} did not become ready: {error}")


def build_wheel(project: Path, directory: Path) -> Path:
    run(sys.executable, "-m", "build", "--wheel", "--outdir", str(directory), str(project))
    (wheel,) = directory.glob("*.whl")
    return wheel


def publisher_requirements(source: Path) -> list[str]:
    from packaging.requirements import Requirement

    document = tomllib.loads((source / "toolkit/pyproject.toml").read_text())
    tools = sorted(
        Requirement(item).name for item in document["project"]["optional-dependencies"]["cli"]
    )
    packages = tomllib.loads((source / "pdm.lock").read_text())["package"]
    requirements = []
    for name in tools:
        (version,) = {item["version"] for item in packages if item["name"] == name}
        requirements.append(f"{name}=={version}")
    return requirements


def publish(project: Path, wheel: Path, source_revision: str) -> None:
    import os

    import httpx
    from inkcre_extension_toolkit.client import RegistryClient
    from inkcre_extension_toolkit.contracts import NativePrepareReleaseRequest
    from inkcre_extension_toolkit.python_distribution import (
        finalize_wheel,
        inspect_installed_extension,
    )

    with TemporaryDirectory() as directory:
        wheel = finalize_wheel(project, wheel, Path(directory))
        content = wheel.read_bytes()
        metadata = inspect_installed_extension(wheel.name, content)
        digest = hashlib.sha256(content).hexdigest()
        token = sys.stdin.readline().strip()
        namespace, name = metadata.name.split("/", 1)
        document = tomllib.loads(project.read_text())
        payload = NativePrepareReleaseRequest.model_validate(
            {
                "version": metadata.version,
                "nickname": document["tool"]["inkcre-extension"]["nickname"],
                "python": {
                    "project": metadata.python.project,
                    "host_sdk": metadata.host_sdk.name,
                    "host_sdk_version": metadata.host_sdk.version,
                    "entry_point": metadata.python.entry_point.model_dump(mode="json"),
                    "source_repository": "https://github.com/InKCre/impl-py",
                    "source_revision": source_revision,
                },
            }
        )
        origin = os.environ["PUBLIC_ORIGIN"]
        with (
            RegistryClient(origin, token=token) as registry,
            httpx.Client(base_url=origin, timeout=30) as client,
        ):
            registry.prepare_native(namespace, name, "python", payload)
            client.post(
                "/legacy/",
                headers={"Authorization": f"Bearer {token}"},
                data={
                    ":action": "file_upload",
                    "protocol_version": "1",
                    "name": metadata.python.project,
                    "version": metadata.python.project_version,
                    "filetype": "bdist_wheel",
                    "metadata_version": "2.4",
                    "sha256_digest": digest,
                },
                files={"content": (wheel.name, content, "application/octet-stream")},
            ).raise_for_status()
            release = registry.publish_native(namespace, name, "python", metadata.version)
            package = client.get(
                f"/packages/{metadata.python.project}/{metadata.python.project_version}/{wheel.name}"
            )
            package.raise_for_status()
            if (
                release.state != "published"
                or hashlib.sha256(package.content).hexdigest() != digest
            ):
                raise RuntimeError("Registry did not return the exact published wheel")
        print(
            json.dumps(
                {
                    "extension": metadata.name,
                    "extension_project": metadata.python.project,
                    "release_version": metadata.version,
                    "wheel_sha256": digest,
                }
            )
        )


def select_core(core: Path, receipt: Path | None) -> dict:
    if receipt is None:
        candidate = json.loads(output("pdm", "run", "core:candidate", cwd=core))
    else:
        candidate = json.loads(receipt.read_text())
    image = candidate.get("image")
    if (
        candidate.get("format") != 1
        or not isinstance(image, str)
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", image)
    ):
        raise RuntimeError("Core candidate must identify a local immutable image")
    if candidate.get("daemon_id") != output("docker", "info", "--format", "{{.ID}}"):
        raise RuntimeError("Core candidate is on a different Docker daemon")
    if receipt is not None:
        manifest = json.loads(
            output(
                "docker",
                "run",
                "--rm",
                "--pull",
                "never",
                image,
                "python",
                "scripts/container.py",
                "db",
                "schema",
                "--json",
            )
        )
        if (
            candidate.get("source_revision") != manifest["source_revision"]
            or candidate.get("contract_revision") != manifest["contract_revision"]
            or candidate.get("schema_digest") != manifest["schema"]["sha256"]
        ):
            raise RuntimeError("Core candidate receipt does not match the embedded schema manifest")
    return candidate


def archive_registry(target: Path) -> str:
    untracked = output(
        "git",
        "ls-files",
        "--others",
        "--exclude-standard",
        "--",
        "src",
        "toolkit",
        "runtimes/core-py",
        "scripts/verify_registry_peer.py",
        "scripts/verify_registry_browser.py",
        "Dockerfile",
        "pyproject.toml",
        "pdm.lock",
        cwd=ROOT,
    )
    if untracked:
        raise RuntimeError(f"Stage new Registry candidate inputs before building:\n{untracked}")
    revision = output("git", "stash", "create", "InKCre Registry candidate", cwd=ROOT)
    revision = revision or output("git", "rev-parse", "HEAD", cwd=ROOT)
    archive(ROOT, revision, target)
    return revision


def start_registry(
    scratch: Path,
    registry_source: Path,
    registry_revision: str,
    stack: ExitStack,
    *,
    public_origin: str = REGISTRY_ORIGIN,
    binding: tuple[str, ...] = (),
) -> tuple[str, str, str, str]:
    image_id = scratch / "registry.id"
    run(
        "docker",
        "build",
        "--load",
        "--provenance=false",
        "--build-arg",
        f"SOURCE_REVISION={registry_revision}",
        "--iidfile",
        str(image_id),
        ".",
        cwd=registry_source,
    )
    registry_image = image_id.read_text().strip()
    network = output("docker", "network", "create", f"inkcre-registry-peer-{uuid4()}")
    stack.callback(run, "docker", "network", "rm", network)
    postgres = launch(
        stack,
        "run",
        "--network",
        network,
        "--network-alias",
        "postgres",
        "--env",
        "POSTGRES_DB=registry",
        "--env",
        "POSTGRES_PASSWORD=fixture",
        POSTGRES,
    )
    launch(stack, "run", "--network", network, "--network-alias", "artifacts", MOTO)
    wait_for(
        "docker",
        "exec",
        postgres,
        "pg_isready",
        "-h",
        "127.0.0.1",
        "-U",
        "postgres",
        label="Disposable PostgreSQL",
    )
    registry_env = docker_environment(
        DATABASE_URL=REGISTRY_DB,
        PUBLIC_ORIGIN=public_origin,
        S3_ENDPOINT_URL=S3_ENDPOINT,
        S3_BUCKET=S3_BUCKET,
        AWS_ACCESS_KEY_ID="testing",
        AWS_SECRET_ACCESS_KEY="testing",
    )
    run(
        "docker",
        "run",
        "--rm",
        "--network",
        network,
        *registry_env,
        registry_image,
        "tortoise",
        "-c",
        "inkcre_extension_registry.migration_config.TORTOISE_ORM",
        "migrate",
    )
    registry = launch(stack, "run", "--network", network, *binding, *registry_env, registry_image)
    live = wait_for(
        "docker",
        "exec",
        registry,
        "python",
        "-c",
        "from urllib.request import urlopen; "
        f"print(urlopen('{REGISTRY_ORIGIN}/livez').read().decode())",
        label="Candidate Registry",
    )
    if json.loads(live).get("revision") != registry_revision:
        raise RuntimeError("Running Registry does not report the candidate revision")
    wait_for(
        "docker",
        "exec",
        registry,
        "python",
        "-c",
        f"import boto3; storage = boto3.client('s3', endpoint_url='{S3_ENDPOINT}'); "
        f"storage.create_bucket(Bucket='{S3_BUCKET}')",
        label="Disposable S3",
    )
    return registry, registry_image, postgres, network


def grant_publisher(registry: str, label: str) -> str:
    token = secrets.token_urlsafe(32)
    run(
        "docker",
        "exec",
        "-i",
        registry,
        "python",
        "-m",
        "inkcre_extension_registry.admin",
        "grant",
        "inkcre",
        "--label",
        label,
        input=token + "\n",
    )
    return token


def verify(core: Path, receipt: Path | None, producer: str) -> None:
    with TemporaryDirectory(prefix="inkcre-cross-repo-") as directory, ExitStack() as stack:
        scratch = Path(directory)
        core_candidate = select_core(core, receipt)
        core_revision = core_candidate["source_revision"]
        registry_source = scratch / "registry"
        core_source = scratch / "core"
        registry_revision = archive_registry(registry_source)
        archive(core, core_revision, core_source)
        runtime_wheel = build_wheel(registry_source / "runtimes/core-py", scratch / "runtime-wheel")
        project = core_source / "extensions" / producer
        extension_wheel = build_wheel(project, scratch / "extension-wheel")

        registry, registry_image, postgres, network = start_registry(
            scratch, registry_source, registry_revision, stack
        )
        run("docker", "exec", postgres, "createdb", "-U", "postgres", "inkcre")
        token = grant_publisher(registry, "disposable peer acceptance")
        publisher = registry_source / "scripts/verify_registry_peer.py"
        for path in (publisher, project / "pyproject.toml", extension_wheel):
            run("docker", "cp", str(path), f"{registry}:/tmp/{path.name}")
        # Install the candidate Toolkit's CLI dependencies only for the disposable publisher.
        publisher_dependencies = "/tmp/registry-publisher"
        run(
            "docker",
            "exec",
            registry,
            "/usr/local/bin/python",
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--only-binary=:all:",
            "--target",
            publisher_dependencies,
            *publisher_requirements(registry_source),
        )
        published = subprocess.check_output(
            [
                "docker",
                "exec",
                "-i",
                "--env",
                f"PYTHONPATH={publisher_dependencies}",
                registry,
                "python",
                "/tmp/verify_registry_peer.py",
                "publish",
                "/tmp/pyproject.toml",
                f"/tmp/{extension_wheel.name}",
                core_revision,
            ],
            input=token + "\n",
            text=True,
        )
        release = json.loads(published)
        print(
            json.dumps(
                {
                    "registry_image": registry_image,
                    "registry_source_revision": registry_revision,
                    "core_image": core_candidate["image"],
                    "core_source_revision": core_revision,
                    **release,
                }
            ),
            flush=True,
        )

        core_password = secrets.token_hex(32)
        core_image = core_candidate["image"]
        run(
            "docker",
            "run",
            "--rm",
            "--network",
            network,
            *docker_environment(
                CORE_DATABASE_PASSWORD=core_password,
                POSTGREST_DATABASE_PASSWORD=secrets.token_hex(32),
                MIGRATION_DATABASE_URL="postgresql+psycopg://postgres:fixture@postgres:5432/inkcre",
            ),
            core_image,
            "python",
            "scripts/container.py",
            "db",
            "init",
            "--profile",
            "runtime",
        )
        runtime_digest = hashlib.sha256(runtime_wheel.read_bytes()).hexdigest()
        peer = launch(
            stack,
            "create",
            "--network",
            f"container:{registry}",
            *docker_environment(
                DATABASE_URL=f"postgresql+psycopg://inkcre_core:{core_password}@postgres:5432/inkcre",
                EXTENSION_REGISTRY_URL=REGISTRY_ORIGIN,
                JWT_SECRET=secrets.token_hex(32),
                OBSRV__LOGGING_BACKEND="none",
                PEER_ID=str(uuid4()),
                PORT="18000",
            ),
            core_image,
            "python",
            "-m",
            "scripts.verify_registry_peer",
            f"/tmp/{runtime_wheel.name}",
            runtime_digest,
            release["release_version"],
            release["wheel_sha256"],
            release["extension"],
            release["extension_project"],
            RESOLVER_BY_PRODUCER[producer],
        )
        run("docker", "cp", str(runtime_wheel), f"{peer}:/tmp/{runtime_wheel.name}")
        run("docker", "start", "--attach", peer)
        if output("docker", "inspect", "--format", "{{.State.ExitCode}}", peer) != "0":
            raise RuntimeError("Candidate Python Peer acceptance failed")


def main() -> None:
    # The inner publication command runs in the Registry image against its own loopback.
    if sys.argv[1:2] == ["publish"]:
        project, wheel, revision = sys.argv[2:]
        publish(Path(project), Path(wheel), revision)
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("core_worktree", type=Path)
    parser.add_argument(
        "--core-receipt", type=Path, help="Reuse a receipt from pdm run core:candidate"
    )
    parser.add_argument("--extension", choices=RESOLVER_BY_PRODUCER, default="capture")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    verify(args.core_worktree.resolve(), args.core_receipt, args.extension)


if __name__ == "__main__":
    main()
