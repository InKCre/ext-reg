"""Qualify the shipped wheels and package delivery boundaries."""

from __future__ import annotations

import email
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import venv
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from wheel.wheelfile import WheelFile

ROOT = Path(__file__).resolve().parents[1]


def check_production_delivery_boundary() -> None:
    from contextlib import redirect_stdout

    import httpx
    import registry_production

    client_type = httpx.Client
    for status, stack, expected_error in [
        (200, "container", None),
        (401, "container", httpx.HTTPStatusError),
        (200, "cedar", ValueError),
    ]:
        events = []
        raw_output = io.BytesIO()
        output = io.TextIOWrapper(raw_output, encoding="utf-8")

        def provider(request, events=events, status=status, stack=stack, raw=raw_output):
            # A redirected, buffered stdout must expose the phase before provider I/O.
            assert b"phase=app_access status=started" in raw.getvalue()
            assert request.headers["Authorization"] == "Bearer synthetic-token"
            events.append((request.method, request.url.path))
            return httpx.Response(status, json={"stack": {"name": stack}})

        def client_factory(*args, provider=provider, **kwargs):
            return client_type(*args, transport=httpx.MockTransport(provider), **kwargs)

        with (
            patch.dict(
                os.environ,
                {
                    "HEROKU_API_KEY": "synthetic-token",
                    "HEROKU_APP_NAME": "owned-fixture",
                    "SOURCE_SHA": "exact-sha",
                },
                clear=True,
            ),
            patch.object(sys, "argv", ["registry_production.py", "--verify"]),
            patch.object(registry_production.httpx, "Client", client_factory),
            patch.object(
                registry_production, "run", side_effect=AssertionError("command in verify")
            ),
            patch.object(
                registry_production,
                "configure_runtime_login",
                side_effect=AssertionError("database mutation in verify"),
            ),
            patch.object(
                registry_production, "smoke", side_effect=AssertionError("smoke in verify")
            ),
            redirect_stdout(output),
        ):
            try:
                registry_production.main()
            except Exception as error:
                assert expected_error is not None and isinstance(error, expected_error)
            else:
                assert expected_error is None
        assert events == [("GET", "/apps/owned-fixture")]
        visible = raw_output.getvalue().decode()
        assert f"status={'failed' if expected_error else 'success'}" in visible
        assert "synthetic-token" not in visible
        output.close()

    environment = {
        "MIGRATION_DATABASE_URL": "postgres://owner:synthetic@localhost/registry",
        "DATABASE_URL": "postgres://registry_app:synthetic@localhost/registry",
        "HEROKU_API_KEY": "synthetic-token",
        "S3_ENDPOINT_URL": "https://objects.invalid",
        "S3_BUCKET": "synthetic-bucket",
        "DOCUMENTATION_ORIGIN_TEMPLATE": "https://docs-{snapshot}.invalid",
        "AWS_ACCESS_KEY_ID": "synthetic-key",
        "AWS_SECRET_ACCESS_KEY": "synthetic-secret",
    }
    for quantity, state, partial_listing, failure in [
        (1, None, False, None),
        (0, "up", False, None),
        (0, "starting", False, None),
        (0, "idle", False, None),
        (0, "unknown", False, None),
        (0, None, True, None),
        (0, None, False, "migration"),
        (0, None, False, "release"),
        (0, None, False, "smoke"),
        (0, "down", False, None),
        (0, "crashed", False, None),
    ]:
        events = []
        output = io.StringIO()

        def provider(
            request: httpx.Request,
            events=events,
            quantity=quantity,
            state=state,
            partial_listing=partial_listing,
        ) -> httpx.Response:
            events.append((request.method, request.url.path))
            if request.url.path.endswith("/formation/web"):
                body = {"type": "web", "quantity": quantity}
            elif request.url.path.endswith("/dynos"):
                body = [] if state is None else [{"type": "web", "state": state}]
                return httpx.Response(206 if partial_listing else 200, json=body)
            else:
                body = {"stack": {"name": "container"}}
            return httpx.Response(200, json=body)

        def command(*args, events=events, failure=failure, **kwargs):
            events.append(tuple(args))
            if (failure == "migration" and args[:2] == ("docker", "run")) or (
                failure == "release" and args[:2] == ("heroku", "container:release")
            ):
                raise RuntimeError("synthetic command failure")
            return ""

        def login(*args, events=events):
            events.append(("database-login",))

        def smoke(*args, events=events, failure=failure):
            events.append(("smoke", *args))
            if failure == "smoke":
                raise RuntimeError("synthetic smoke failure")

        refused = quantity != 0 or state in {"up", "starting", "idle", "unknown"} or partial_listing
        with (
            httpx.Client(
                base_url="https://api.heroku.com/", transport=httpx.MockTransport(provider)
            ) as client,
            patch.dict(os.environ, environment),
            patch.object(registry_production, "run", command),
            patch.object(registry_production, "configure_runtime_login", login),
            patch.object(registry_production, "smoke", smoke),
            redirect_stdout(output),
        ):
            try:
                registry_production.deploy(client, "owned-fixture", "verified-image", "exact-sha")
            except RuntimeError:
                assert refused or failure
            else:
                assert not refused and not failure
        if refused:
            assert all(event[0] == "GET" for event in events), events
            assert "phase=stopped_web_check status=failed" in output.getvalue()
        if failure in {"migration", "release"}:
            assert not any(event[:2] == ("heroku", "ps:scale") for event in events)
            assert f"phase={failure} status=failed" in output.getvalue()
        if not refused and failure not in {"migration", "release"}:
            scale = ("heroku", "ps:scale", "web=1:eco", "--app", "owned-fixture")
            release = ("heroku", "container:release", "web", "--app", "owned-fixture")
            assert events.count(scale) == 1 and events.index(release) < events.index(scale)
            assert (
                "docker",
                "tag",
                "verified-image",
                "registry.heroku.com/owned-fixture/web",
            ) in events
            assert ("smoke", "https://registry.inkcre.dev", "exact-sha") in events
        if failure == "migration":
            assert not any(event[0] in {"PATCH", "database-login"} for event in events)
        if failure == "smoke":
            assert "phase=smoke status=failed" in output.getvalue()
        assert "synthetic-secret" not in output.getvalue()
    print("Production stopped-web gate and ordered failure boundaries passed.")


def check_preview_catalog(python: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="registry-preview-check-") as temporary:
        root = Path(temporary)
        artifact = root / "remote"
        artifact.mkdir()
        (artifact / "mf-manifest.json").write_text(
            json.dumps(
                {
                    "metaData": {
                        "publicPath": "./",
                        "remoteEntry": {"name": "remoteEntry.js", "path": ""},
                    }
                }
            )
        )
        (artifact / "remoteEntry.js").write_text("export const check = true;")
        producer = root / "package.json"
        producer.write_text(
            json.dumps(
                {
                    "version": "1.10.0",
                    "inkcre": {
                        "name": "check/catalog",
                        "nickname": "Catalog check",
                        "module_federation": {
                            "host_sdk": "@inkcre/core",
                            "host_sdk_version": ">=0.3.0 <0.4.0",
                        },
                    },
                }
            )
        )
        python_producer = root / "pyproject.toml"
        python_producer.write_text(
            """[project]
name = "inkcre-acceptance-preview"
version = "1.2.3"

[project.entry-points."inkcre.core.extensions"]
catalog = "extensions.catalog:Extension"

[tool.inkcre-extension]
name = "check/catalog"
nickname = "Catalog check"
host-sdk = "core-py"
host-sdk-version = "^1.0.0"
"""
        )
        wheel = root / "inkcre_acceptance_preview-1.2.3-py3-none-any.whl"
        wheel_info = "inkcre_acceptance_preview-1.2.3.dist-info/"
        with WheelFile(wheel, "w") as package:
            package.writestr(
                "extensions/catalog/__init__.py",
                """from inkcre_extension_runtime_core_py import ExtensionBase


class Extension(ExtensionBase, ext_id="catalog"):
    marker = "preview wheel"

    @classmethod
    def on_start(cls, app):
        cls._model().start()

    @classmethod
    async def on_close(cls):
        cls._model().close()
""",
            )
            package.writestr(
                wheel_info + "METADATA",
                "Metadata-Version: 2.3\nName: inkcre-acceptance-preview\nVersion: 1.2.3\n\n",
            )
            package.writestr(
                wheel_info + "WHEEL",
                "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            )
            package.writestr(
                wheel_info + "entry_points.txt",
                "[inkcre.core.extensions]\ncatalog = extensions.catalog:Extension\n",
            )
            package.writestr(
                wheel_info + "inkcre-extension.json",
                json.dumps(
                    {
                        "schema_version": 1,
                        "name": "check/catalog",
                        "version": "1.2.3",
                        "host_sdk": {"name": "core-py", "version": "^1.0.0"},
                        "python": {
                            "project": "inkcre-acceptance-preview",
                            "project_version": "1.2.3",
                            "entry_point": {
                                "group": "inkcre.core.extensions",
                                "name": "catalog",
                                "object": "extensions.catalog:Extension",
                            },
                        },
                    }
                ),
            )
        inventory = root / "inventory.json"
        inventory.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "distributions": [
                        {
                            "kind": "module_federation",
                            "producer": producer.name,
                            "artifact": artifact.name,
                        },
                        {
                            "kind": "python",
                            "producer": python_producer.name,
                            "artifact": wheel.name,
                        },
                    ],
                }
            )
        )
        output = root / "output"
        rewrites: dict[str, str] = {}

        class PreviewHandler(SimpleHTTPRequestHandler):
            def do_GET(self) -> None:
                self.path = rewrites.get(self.path, self.path)
                super().do_GET()

            def log_message(self, format, *args) -> None:
                pass

        with ThreadingHTTPServer(
            ("127.0.0.1", 0), partial(PreviewHandler, directory=output)
        ) as server:
            origin = f"http://127.0.0.1:{server.server_port}"
            subprocess.run(
                [
                    str(python),
                    "-I",
                    str(python.parent / "inkcre-ext"),
                    "preview",
                    "build",
                    "--inventory",
                    str(inventory),
                    "--public-origin",
                    origin,
                    "--output",
                    str(output),
                ],
                cwd=root,
                check=True,
            )
            for line in (output / "_redirects").read_text().splitlines():
                route, target, status = line.split()
                assert status == "200", line
                rewrites[route] = target

            # A misrouted Python request can receive the Web release at the same version.
            distribution = "/v2/extensions/check/catalog/distributions/"
            web = distribution + "module_federation/releases/1.10.0"
            rewrites[distribution + "python/releases/1.10.0"] = rewrites[web]
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                subprocess.run(
                    [str(python), "-I", str(ROOT / "scripts/check_installed_runtime.py"), origin],
                    cwd=root,
                    check=True,
                    timeout=60,
                )
            finally:
                server.shutdown()
                thread.join()


def check_native_toolkit_cli(python: Path) -> None:
    with tempfile.TemporaryDirectory() as directory:
        fixture = Path(directory)
        site = fixture / "site"
        site.mkdir()
        (site / "index.html").write_text("<!doctype html><title>Native documentation</title>")
        cli = [str(python), "-I", str(python.parent / "inkcre-ext"), "docs", "pack"]
        args = [
            "--site",
            str(site),
            "--name",
            "check/extension",
            "--version",
            "1.0.0",
            "--distribution",
            "python",
            "--scope",
            "global",
            "--source-repository",
            "https://example.invalid/check",
            "--source-revision",
            "exact",
        ]

        def pack(label: str, *extra: str):
            output = fixture / label
            subprocess.run([*cli, *args, "--output", str(output), *extra], cwd=fixture, check=True)
            with zipfile.ZipFile(output / "documentation.zip") as archive:
                assert archive.read("index.html") == (site / "index.html").read_bytes()
            return json.loads((output / "candidate.json").read_text())

        first = pack("first")
        assert first["distribution"] == "python" and first["scope"] == "global"
        assert first["expected_etag"] is None
        etag = '"' + "a" * 64 + '"'
        snapshot = "b" * 32
        revision = pack("revision", "--snapshot-id", snapshot, "--if-match", etag)
        assert revision["expected_etag"] == etag
        assert revision["metadata"]["snapshot_id"] == snapshot
        assert first["metadata"]["snapshot_id"] != snapshot
    print("Installed Toolkit CLI persists native documentation identity.")


def check_coordinated_version_preparation() -> None:
    """Exercise the real CLI on a disposable Git history, without editing this checkout."""
    from release import projects

    with tempfile.TemporaryDirectory() as directory:
        fixture = Path(directory)
        base = "HEAD"
        archive = subprocess.check_output(["git", "archive", base], cwd=ROOT)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(fixture, filter="data")

        def git(*arguments):
            return subprocess.check_output(
                ["git", *arguments], cwd=fixture, stderr=subprocess.DEVNULL
            )

        git("init", "--quiet")
        git("config", "user.name", "Registry qualification")
        git("config", "user.email", "qualification@example.invalid")
        for project in projects():
            path = fixture / project.pyproject.relative_to(ROOT)
            version = ".".join(map(str, project.version))
            major, minor, patch = project.version
            previous = (
                (major, minor, patch - 1)
                if patch
                else (major, minor - 1, 0)
                if minor
                else (major - 1, 0, 0)
            )
            baseline_version = ".".join(map(str, previous))
            path.write_text(
                path.read_text().replace(
                    f'version = "{version}"', f'version = "{baseline_version}"', 1
                )
            )
            (fixture / project.changelog.relative_to(ROOT)).write_text("# Changelog\n\n## 0.0.0\n")
        git("add", ".")
        git("commit", "--quiet", "-m", "baseline")
        baseline = git("rev-parse", "HEAD").decode().strip()
        for project in projects():
            for path in (project.pyproject, project.changelog):
                shutil.copyfile(path, fixture / path.relative_to(ROOT))
            target = fixture / project.fragments.relative_to(ROOT)
            shutil.rmtree(target, ignore_errors=True)
            target.mkdir()
        shutil.copyfile(ROOT / "scripts/release.py", fixture / "scripts/release.py")
        (fixture / "src/qualification.py").write_text("# Observable behavior-path candidate.\n")
        git("add", ".")
        git("commit", "--quiet", "-m", "coordinated candidate")

        def check(*arguments):
            return subprocess.run(
                [sys.executable, "scripts/release.py", "check", "--base", baseline, *arguments],
                cwd=fixture,
                capture_output=True,
                text=True,
                check=False,
            )

        strict = check()
        assert strict.returncode and "release PR contains behavior changes" in strict.stderr
        flag = "--allow-feature-version-preparation"
        admitted = check(flag)
        assert admitted.returncode == 0, admitted.stderr
        residual = fixture / ".changes/+residual.fixed.md"
        residual.write_text("An unconsumed release intent.\n")
        rejected = check(flag)
        assert rejected.returncode and "unconsumed fragments" in rejected.stderr
        residual.unlink()
        changelog = fixture / "CHANGELOG.md"
        original = changelog.read_text()
        root_version = ".".join(map(str, projects()[0].version))
        changelog.write_text(original.replace(f"## {root_version}", "## 99.0.0", 1))
        rejected = check(flag)
        assert rejected.returncode and "prepared changelog must begin" in rejected.stderr
        changelog.write_text(original)
        project_file = fixture / "pyproject.toml"
        original = project_file.read_text()
        project_file.write_text(
            original.replace(f'version = "{root_version}"', 'version = "0.0.0"', 1)
        )
        rejected = check(flag)
        assert rejected.returncode and "prepared version must increase" in rejected.stderr
        root_project = projects()[0]
        major, minor, patch = root_project.version
        previous = (
            (major, minor, patch - 1)
            if patch
            else (major, minor - 1, 0)
            if minor
            else (major - 1, 0, 0)
        )
        unchanged = ".".join(map(str, previous))
        project_file.write_text(
            original.replace(f'version = "{root_version}"', f'version = "{unchanged}"', 1)
        )
        rejected = check(flag)
        assert (
            rejected.returncode and "version and changelog must change together" in rejected.stderr
        )
    print("Coordinated version CLI admission and strict residual boundaries passed.")


def wheel_requirements(wheel: Path) -> dict[str, Requirement]:
    with zipfile.ZipFile(wheel) as archive:
        (path,) = (n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
        metadata = email.message_from_bytes(archive.read(path))
    return {
        canonicalize_name(req.name): req
        for req in map(Requirement, metadata.get_all("Requires-Dist", []))
    }


def main() -> None:
    check_production_delivery_boundary()
    check_coordinated_version_preparation()
    wheels = []
    for directory in (ROOT, ROOT / "toolkit", ROOT / "runtimes/core-py"):
        project = tomllib.loads((directory / "pyproject.toml").read_text())["project"]
        wheels.append(
            ROOT
            / "dist"
            / f"{project['name'].replace('-', '_')}-{project['version']}-py3-none-any.whl"
        )
    toolkit_requirements = wheel_requirements(wheels[1])
    assert "inkcre-extension-registry" not in toolkit_requirements, (
        "Toolkit cannot depend on the Registry service"
    )
    requirement = wheel_requirements(wheels[0])["inkcre-extension-toolkit"]
    # 0.2.1 lacks documentation admission, even if the workspace import succeeds.
    assert "0.2.1" not in requirement.specifier, (
        "Registry wheel admits Toolkit without documentation API"
    )
    with tempfile.TemporaryDirectory(prefix="registry-wheel-check-") as temporary:
        environment = Path(temporary)
        venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(environment)
        python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                *map(str, wheels),
            ],
            cwd=environment,
            check=True,
        )
        subprocess.run([str(python), "-I", "-m", "pip", "check"], cwd=environment, check=True)
        subprocess.run(
            [
                str(python),
                "-I",
                "-c",
                "from inkcre_extension_registry.service.app import create_app; create_app()",
            ],
            cwd=environment,
            check=True,
        )
        toolkit_wheel = next(path for path in wheels if "inkcre_extension_toolkit-" in path.name)
        subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                f"{toolkit_wheel}[cli]",
            ],
            cwd=environment,
            check=True,
        )
        check_native_toolkit_cli(python)
        check_preview_catalog(python)
    print("Registry, Toolkit and Python Runtime isolated wheel installation and acceptance passed.")


if __name__ == "__main__":
    main()
