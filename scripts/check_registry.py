"""Exercise Registry migrations and HTTP behavior on a disposable PostgreSQL database.

REGISTRY_TEST_DATABASE_URL must identify an empty disposable database. S3 is a
local Moto server; no Cloudflare credentials or deployed resources are used.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import io
import json
import logging
import os
import secrets
import zipfile
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest.mock import patch
from urllib.parse import quote

import httpx
import psycopg
from asyncpg.exceptions import ForeignKeyViolationError
from check_documentation import check_documentation
from moto.server import ThreadedMotoServer
from registry_database import configure_runtime_login
from tortoise import Tortoise
from tortoise.backends.base.executor import EXECUTOR_CACHE
from tortoise.context import TortoiseContext
from tortoise.migrations.autodetector import MigrationAutodetector
from tortoise.migrations.executor import MigrationExecutor, MigrationTarget
from tortoise.migrations.graph import MigrationKey
from tortoise.transactions import in_transaction

from inkcre_extension_registry.service import database as db
from inkcre_extension_registry.service import repository
from inkcre_extension_registry.service.app import create_app
from inkcre_extension_registry.service.settings import database_config


def archive(files: dict[str, str]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as bundle:
        for name, content in files.items():
            bundle.writestr(name, content)
    return output.getvalue()


async def journey(client: httpx.AsyncClient, token: str, other_token: str, artifacts) -> None:
    authorization = {"Authorization": f"Bearer {token}"}

    async def request(method: str, path: str, expected: int = 200, *, private=False, **kwargs):
        response = await client.request(
            method,
            path,
            headers={**(authorization if private else {}), **kwargs.pop("headers", {})},
            **kwargs,
        )
        assert response.status_code == expected, (
            f"{method} {path}: {response.status_code}: {response.text[:800]}"
        )
        return response

    root = "/v2/extensions/check/extension/distributions"
    python_path, mf_path = (
        root + "/python/releases/1.0.0",
        root + "/module_federation/releases/2.0.0",
    )
    provenance = {
        "source_repository": "https://example.invalid/check",
        "source_revision": "fixed-revision",
    }
    python = {
        **provenance,
        "project": "check-extension",
        "host_sdk": "core-py",
        "host_sdk_version": "^1.0.0",
        "entry_point": {
            "group": "inkcre.core.extensions",
            "name": "check",
            "object": "check:Extension",
        },
    }
    mf = {**provenance, "host_sdk": "@inkcre/core", "host_sdk_version": "^1.0.0"}
    py_prepare = {"nickname": "Check", "version": "1.0.0", "python": python}
    mf_prepare = {"nickname": "Check", "version": "2.0.0", "module_federation": mf}
    await request(
        "POST", "/v1/extensions/check/extension/releases", 410, private=True, json=py_prepare
    )
    await request("POST", root + "/python/releases", 401, json=py_prepare)
    await request(
        "POST",
        root.replace("check/", "other/") + "/python/releases",
        403,
        private=True,
        json=py_prepare,
    )
    await request("POST", root + "/python/releases", private=True, json=py_prepare)
    await request("POST", root + "/python/releases", private=True, json=py_prepare)
    await request(
        "POST",
        root + "/python/releases",
        409,
        private=True,
        json={**py_prepare, "python": {**python, "source_revision": "different"}},
    )
    await request("POST", root + "/python/releases", 409, private=True, json=mf_prepare)
    await request(
        "POST",
        root + "/python/releases",
        422,
        private=True,
        json={**py_prepare, "module_federation": mf},
    )
    await request("POST", root + "/module_federation/releases", private=True, json=mf_prepare)
    await request("GET", python_path, 404)
    await request("POST", python_path + "/publish", 409, private=True)
    await request("POST", mf_path + "/publish", 409, private=True)
    snapshot = archive(
        {
            "mf-manifest.json": json.dumps(
                {
                    "metaData": {
                        "publicPath": "./",
                        "remoteEntry": {"name": "remoteEntry.js", "path": ""},
                    }
                }
            ),
            "remoteEntry.js": "export const check = true;",
            "index.html": "<!doctype html><title>Check extension</title><p>Static content</p>",
            "style.css": "p { color: blue; }",
            "document.xml": "<?xml version='1.0'?><check>Static content</check>",
            "icon.svg": '<svg xmlns="http://www.w3.org/2000/svg"><title>Check</title></svg>',
            "page.xhtml": '<html xmlns="http://www.w3.org/1999/xhtml"><title>Check</title></html>',
        }
    )
    await request(
        "POST",
        mf_path + "/module-federation",
        private=True,
        files={"content": ("extension.zip", snapshot)},
    )
    stored_mf = await db.ModuleFederationDistribution.get()
    remote_key = stored_mf.manifest_r2_key.removesuffix("mf-manifest.json") + "remoteEntry.js"
    artifacts.client.delete_object(Bucket=artifacts.bucket, Key=remote_key)
    await request("POST", mf_path + "/publish", 409, private=True)
    await artifacts.put(remote_key, b"export const check = true;", content_type="text/javascript")
    mf_record = (await request("POST", mf_path + "/publish", private=True)).json()
    assert mf_record["distribution"] == "module_federation" and mf_record["python"] is None
    await request("GET", python_path, 404)
    web_only = (await request("GET", "/explore/check/extension")).text
    assert 'aria-label="Distribution"' not in web_only
    metadata = "Metadata-Version: 2.3\nName: check-extension\nVersion: 1.0.0\n\n"

    def platform_wheel(tag: str, source: str = "class Extension: pass\n") -> bytes:
        return archive(
            {
                "check.py": source,
                "check_extension-1.0.0.dist-info/METADATA": metadata,
                "check_extension-1.0.0.dist-info/entry_points.txt": (
                    "[inkcre.core.extensions]\ncheck = check:Extension\n"
                ),
                "check_extension-1.0.0.dist-info/WHEEL": (
                    f"Wheel-Version: 1.0\nRoot-Is-Purelib: false\nTag: {tag}\n"
                ),
                "check_extension-1.0.0.dist-info/RECORD": "",
            }
        )

    linux_tag = "cp313-cp313-manylinux_2_17_x86_64"
    macos_tag = "cp313-cp313-macosx_11_0_arm64"
    wheel = platform_wheel(linux_tag)
    wheel_name = f"check_extension-1.0.0-{linux_tag}.whl"
    macos_wheel = platform_wheel(macos_tag)
    macos_wheel_name = f"check_extension-1.0.0-{macos_tag}.whl"
    upload = {
        ":action": "file_upload",
        "protocol_version": "1",
        "name": "check-extension",
        "version": "1.0.0",
        "filetype": "bdist_wheel",
        "metadata_version": "2.3",
        "sha256_digest": hashlib.sha256(wheel).hexdigest(),
    }
    await request(
        "POST",
        "/legacy/",
        409,
        private=True,
        data={**upload, "sha256_digest": "0" * 64},
        files={"content": (wheel_name, wheel)},
    )
    for _ in range(2):
        await request(
            "POST", "/legacy/", private=True, data=upload, files={"content": (wheel_name, wheel)}
        )
    file = await db.PythonFile.get()
    artifacts.client.delete_object(Bucket=artifacts.bucket, Key=file.metadata_r2_key)
    await request("POST", python_path + "/publish", 409, private=True)
    await artifacts.put(
        file.metadata_r2_key, metadata.encode(), content_type="application/octet-stream"
    )
    head = artifacts.head

    async def interleave_upload(key):
        stored = await head(key)
        if key == file.r2_key:
            await request(
                "POST",
                "/legacy/",
                private=True,
                data={**upload, "sha256_digest": hashlib.sha256(macos_wheel).hexdigest()},
                files={"content": (macos_wheel_name, macos_wheel)},
            )
        return stored

    # The candidate is read before object I/O. Commit a second upload before that I/O returns.
    with patch.object(artifacts, "head", interleave_upload):
        async with asyncio.timeout(10):
            conflict = await request("POST", python_path + "/publish", 409, private=True)
    assert "Distributions changed during publication" in conflict.text
    await request("GET", python_path, 404)
    files = await db.PythonFile.all().order_by("filename")
    assert len(files) == 2
    assert {item.filename for item in files} == {wheel_name, macos_wheel_name}
    assert len({item.r2_key for item in files}) == 2
    assert {item.metadata_r2_key for item in files} == {file.metadata_r2_key}
    assert {item.core_metadata_sha256 for item in files} == {
        hashlib.sha256(metadata.encode()).hexdigest()
    }
    conflicting_wheel = platform_wheel(linux_tag, "class Extension: changed = True\n")
    await request(
        "POST",
        "/legacy/",
        409,
        private=True,
        data={**upload, "sha256_digest": hashlib.sha256(conflicting_wheel).hexdigest()},
        files={"content": (wheel_name, conflicting_wheel)},
    )
    py_record = (await request("POST", python_path + "/publish", private=True)).json()
    assert py_record["distribution"] == "python" and py_record["module_federation"] is None
    assert py_record["state"] == "published" and py_record["python"]
    retry = await request("POST", python_path + "/publish", private=True)
    assert retry.json() == py_record
    py_versions = (await request("GET", root + "/python")).json()["releases"]
    mf_versions = (await request("GET", root + "/module_federation")).json()["releases"]
    assert [r["version"] for r in py_versions] == ["1.0.0"] and [
        r["version"] for r in mf_versions
    ] == ["2.0.0"]
    await check_catalog_handoff(request)
    assert (await request("GET", "/v1/extensions")).json() == []
    await request("GET", "/v1/extensions/check/extension/releases/1.0.0", 404)
    simple_path = "/simple/check-extension/"
    simple_headers = {"Accept": "application/vnd.pypi.simple.v1+json"}
    project_response = await request("GET", simple_path, headers=simple_headers)
    assert project_response.headers["content-type"] == simple_headers["Accept"]
    project = project_response.json()
    assert project["versions"] == ["1.0.0"]
    assert len(project["files"]) == 2
    for item in project["files"]:
        upload_time = item["upload-time"]
        assert upload_time.endswith("Z")
        assert datetime.fromisoformat(upload_time).tzinfo is UTC
        assert item["yanked"] is False
    package = f"/packages/check-extension/1.0.0/{wheel_name}"
    remote = "/extensions/check/extension/2.0.0/module-federation/remoteEntry.js"
    assert 'href="/simple/check-extension/"' in (await request("GET", "/simple/")).text
    index = (await request("GET", "/simple/check-extension/")).text
    assert f'href="{package}#sha256={upload["sha256_digest"]}"' in index
    assert f'data-core-metadata="sha256={hashlib.sha256(metadata.encode()).hexdigest()}"' in index
    assert (await request("GET", package)).content == wheel
    assert (await request("GET", package + ".metadata")).content == metadata.encode()
    macos_package = f"/packages/check-extension/1.0.0/{macos_wheel_name}"
    assert (await request("GET", macos_package)).content == macos_wheel
    assert (await request("GET", macos_package + ".metadata")).content == metadata.encode()
    assert (await request("GET", remote)).content == b"export const check = true;"
    mf_base = remote.removesuffix("remoteEntry.js")
    for path, media_type, sandboxed in (
        (package, "application/octet-stream", False),
        (remote, "text/javascript", False),
        (mf_base + "index.html", "text/html", True),
        (mf_base + "style.css", "text/css", False),
        (mf_base + "document.xml", "application/xml", True),
        (mf_base + "icon.svg", "image/svg+xml", True),
        (mf_base + "page.xhtml", "application/xhtml+xml", True),
    ):
        fetched = await request("GET", path)
        assert fetched.headers["content-type"].split(";")[0] == media_type
        head = await request("HEAD", path)
        assert not head.content and head.headers["content-type"] == fetched.headers["content-type"]
        assert head.headers["content-length"] == str(len(fetched.content))
        unchanged = await request(
            "GET", path, 304, headers={"If-None-Match": fetched.headers["etag"]}
        )
        unchanged_head = await request(
            "HEAD", path, 304, headers={"If-None-Match": fetched.headers["etag"]}
        )
        assert not unchanged.content and not unchanged_head.content
        for response in (fetched, head, unchanged, unchanged_head):
            assert response.headers["etag"] == fetched.headers["etag"]
            assert response.headers["access-control-allow-origin"] == "*"
            assert response.headers["cache-control"] == "public, no-cache"
            assert response.headers["x-content-type-options"] == "nosniff"
            assert response.headers.get("content-security-policy") == (
                "sandbox" if sandboxed else None
            )
    for path in (mf_path, package + ".metadata"):
        assert "content-security-policy" not in (await request("GET", path)).headers
    ui_policy = (await request("GET", "/explore/check/extension")).headers[
        "content-security-policy"
    ]
    assert "sandbox" not in ui_policy
    yank_reason = "withdraw Python only"
    yank = await request("POST", python_path + "/yank", private=True, json={"reason": yank_reason})
    assert yank.json() == {**py_record, "state": "yanked"}
    retry = await request("POST", python_path + "/yank", private=True, json={"reason": yank_reason})
    assert retry.json() == yank.json()
    await request("POST", python_path + "/yank", 409, private=True, json={"reason": "different"})
    yanked_project = (await request("GET", simple_path, headers=simple_headers)).json()
    assert [item["yanked"] for item in yanked_project["files"]] == [yank_reason] * 2
    assert (await request("GET", mf_path)).json()["state"] == "published"
    web_only = (await request("GET", "/explore/check/extension")).text
    assert 'aria-label="Distribution"' not in web_only
    await request("GET", package)
    restored = await request("POST", python_path + "/unyank", private=True)
    assert restored.json() == py_record
    await check_release_receipts(request, python_path, py_record)
    legacy = await db.Release.create(
        extension_id="check/extension",
        version="1.0.0",
        state="published",
        visible_distributions=["python"],
    )
    py = await db.PythonDistribution.get()
    py.legacy_release = legacy
    await py.save(update_fields=["legacy_release_id"])
    historical = (await request("GET", "/v1/extensions/check/extension/releases/1.0.0")).json()
    assert (
        historical["python"]
        and historical["module_federation"] is None
        and "distribution" not in historical
    )
    await db.NativeRelease.filter(distribution="python").update(state="blocked")
    assert (await request("GET", "/v1/extensions")).json() == []
    await request("GET", python_path, 451)
    await request("GET", package, 451, headers={"If-None-Match": "*"})
    await request("GET", "/v1/extensions/check/extension/releases/1.0.0", 451)
    await request("GET", mf_path)
    await request("GET", remote)
    await db.NativeRelease.filter(distribution="python").update(state="published")
    await check_documentation(client, token, other_token, artifacts)
    await db.Credential.all().update(disabled=True)
    await request("GET", "/v2/publisher", 401, private=True)


async def check_release_receipts(request, path: str, published: dict) -> None:
    release = db.NativeRelease.filter(
        extension_id=published["name"],
        distribution=published["distribution"],
        version=published["version"],
    )

    async def after_commit(command: str, intervening_change):
        committed = asyncio.Event()
        resume = asyncio.Event()

        @asynccontextmanager
        async def pause_after_commit():
            async with in_transaction():
                yield
            committed.set()
            await resume.wait()

        # TaskGroup cancels the paused request if the change fails or never reaches the barrier.
        async with asyncio.timeout(10), asyncio.TaskGroup() as group:
            with patch.object(repository, "in_transaction", pause_after_commit):
                response = group.create_task(request("POST", path + command, private=True))
                await committed.wait()
            await intervening_change()
            resume.set()
        return response.result().json()

    async def restore():
        await request("POST", path + "/unyank", private=True)

    yank_receipt = await after_commit("/yank", restore)
    assert yank_receipt == {**published, "state": "yanked"}
    assert (await request("GET", path)).json() == published

    async def block():
        updated = await release.update(state="blocked")
        assert updated == 1

    # A published release makes this unyank idempotent. The later operator block affects GET.
    unyank_receipt = await after_commit("/unyank", block)
    assert unyank_receipt == published
    await request("GET", path, 451)
    for command in ("/publish", "/yank", "/unyank"):
        await request("POST", path + command, 409, private=True)
    await release.update(state="published")

    @asynccontextmanager
    async def fail_at_commit():
        async with in_transaction() as connection:
            yield
            # The statement succeeds, but the deferred constraint rejects the actual COMMIT.
            await connection.execute_script(
                "CREATE TEMP TABLE receipt_commit_check (id integer PRIMARY KEY, "
                "parent_id integer REFERENCES receipt_commit_check(id) INITIALLY DEFERRED) "
                "ON COMMIT DROP; INSERT INTO receipt_commit_check VALUES (1, 2);"
            )

    with patch.object(repository, "in_transaction", fail_at_commit):
        try:
            await request("POST", path + "/yank", private=True)
        except ForeignKeyViolationError as error:
            assert error.constraint_name == "receipt_commit_check_parent_id_fkey"
        else:
            raise AssertionError("Rejected commit returned a successful command receipt")
    assert (await request("GET", path)).json() == published


async def check_catalog_handoff(request) -> None:
    detail = "/explore/check/extension"
    origin = "https://app.example"
    canonical = f"app_origin={quote(origin)}"
    catalog = await request("GET", "/", params={"client_origin": origin + "/"})
    page = await request("GET", f"{detail}?{canonical}")
    assert f'href="{detail}?{canonical}"' in catalog.text
    install = "/extensions?install=check%2Fextension&distribution=module_federation&version=2.0.0"
    assert f'href="{origin}{install}"' in html.unescape(page.text)
    for query, expected_origin in (
        ({"client_origin": origin + "/"}, origin),
        ({"app_origin": "https://APP.example:443", "client_origin": origin}, origin),
        ({"app_origin": "http://[::1]:5173"}, "http://[::1]:5173"),
        ({}, "https://app.inkcre.dev"),
    ):
        page = await request("GET", detail, params=query)
        assert f'href="{expected_origin}{install}"' in html.unescape(page.text)
    python = await request("GET", detail, params={"distribution": "python", "version": "1.0.0"})
    assert 'href="/simple/check-extension/"' in python.text
    preview_origin = "https://preview.example.test:8443"
    preview_query = f"app_origin={quote(preview_origin)}"
    preview_detail = f"{detail}?{preview_query}"
    python_link = f"{detail}?distribution=python&{preview_query}"
    web_link = f"{detail}?distribution=module_federation&{preview_query}"
    preview_catalog = await request("GET", "/", params={"app_origin": preview_origin})
    assert f'href="{preview_detail}"' in html.unescape(preview_catalog.text)
    preview = await request("GET", preview_detail)
    assert f'href="{python_link}"' in html.unescape(preview.text)
    python = await request("GET", python_link)
    assert f'href="{web_link}"' in html.unescape(python.text)
    web = await request("GET", web_link)
    assert f'href="{preview_origin}{install}"' in html.unescape(web.text)
    for path in ("/", detail):
        await request(
            "GET",
            path,
            400,
            params={"app_origin": origin, "client_origin": "https://other.example"},
        )
    await request("GET", detail, 400, params={"app_origin": "http://app.example"})


def require_fresh_database(url: str) -> None:
    with psycopg.connect(url, autocommit=True, connect_timeout=10) as connection:
        occupied = connection.execute(
            """SELECT EXISTS (SELECT FROM pg_catalog.pg_tables WHERE schemaname = 'public')
                OR EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'registry_app')"""
        ).fetchone()
    if occupied and occupied[0]:
        raise SystemExit(
            "Registry acceptance needs a fresh disposable PostgreSQL instance. "
            "The target already contains public tables or the registry_app role."
        )


def check_python_file_constraints(url: str) -> None:
    with psycopg.connect(url) as connection:
        connection.execute("SET TRANSACTION READ ONLY")
        unique_columns = {
            tuple(columns)
            for (columns,) in connection.execute(
                """
                SELECT array_agg(attribute.attname ORDER BY key.position)
                FROM pg_index AS index
                CROSS JOIN LATERAL unnest(index.indkey) WITH ORDINALITY
                    AS key(attribute_number, position)
                JOIN pg_attribute AS attribute
                    ON attribute.attrelid = index.indrelid
                    AND attribute.attnum = key.attribute_number
                WHERE index.indrelid = 'python_files'::regclass AND index.indisunique
                GROUP BY index.indexrelid
                """
            )
        }
    assert ("metadata_r2_key",) not in unique_columns, unique_columns
    assert ("r2_key",) in unique_columns, unique_columns
    assert ("distribution_id", "filename") in unique_columns, unique_columns
    print("PostgreSQL catalog confirms shared metadata keys and unique wheel identities.")


def check_runtime_permissions(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        for statement in (
            "CREATE TABLE forbidden (id integer)",
            "ALTER TABLE namespaces ADD COLUMN forbidden integer",
            "DELETE FROM tortoise_migrations",
            "CREATE ROLE forbidden NOLOGIN",
        ):
            try:
                with connection.transaction():
                    connection.execute(statement)
                    raise AssertionError("Runtime login unexpectedly has migration authority")
            except psycopg.errors.InsufficientPrivilege:
                pass


async def check_native_upgrade(executor: MigrationExecutor) -> None:
    """Replay a populated pre-v2 schema through the admitted migration boundary."""
    from tortoise.migrations.schema_generator.state import State
    from tortoise.migrations.schema_generator.state_apps import StateApps

    target = MigrationKey("models", "0004_documentation_ownership")
    await executor.migrate([MigrationTarget(target.app_label, target.name)], direction="forward")
    state = State(models={}, apps=StateApps(default_connections={"models": "default"}))
    for key in executor.loader.graph.forwards_plan(target):
        await executor.loader.graph.nodes[key].apply(state, dry_run=True, schema_editor=None)
    old = {
        name: state.apps.get_model("models." + name)
        for name in (
            "Namespace",
            "Extension",
            "Release",
            "PythonDistribution",
            "ModuleFederationDistribution",
            "PythonFile",
            "DocumentationSnapshot",
            "DocumentationSet",
        )
    }
    namespace = await old["Namespace"].create(name="upgrade")
    extension = await old["Extension"].create(
        name="upgrade/mail", namespace=namespace, nickname="Upgrade"
    )
    legacy = await old["Release"].create(
        extension=extension, version="1.0.0", state="published", published_at=datetime.now(UTC)
    )
    python = await old["PythonDistribution"].create(
        release=legacy,
        normalized_project="upgrade-mail",
        project_version="1.0.0",
        host_sdk="core-py",
        host_sdk_range="^1.0.0",
        entry_group="inkcre.core.extensions",
        entry_name="upgrade",
        entry_object="upgrade:Extension",
        source_repository="https://example.invalid",
        source_revision="old-source",
    )
    await old["ModuleFederationDistribution"].create(
        release=legacy,
        host_sdk="@inkcre/core",
        host_sdk_range="^1.0.0",
        source_repository="https://example.invalid",
        source_revision="old-source",
    )
    await old["PythonFile"].create(
        distribution=python,
        filename="upgrade_mail-1.0.0-py3-none-any.whl",
        sha256="a" * 64,
        size=4,
        filetype="bdist_wheel",
        core_metadata_sha256="b" * 64,
        r2_key="preserved/wheel",
        metadata_r2_key="preserved/metadata",
    )
    snapshot = await old["DocumentationSnapshot"].create(
        id="c" * 32,
        release=legacy,
        scope="global",
        content_sha256="d" * 64,
        entry="index.html",
        source_repository="https://example.invalid",
        source_revision="old-source",
        files={"index.html": {"media_type": "text/html", "size": 4}},
        etag="e" * 64,
    )
    await old["DocumentationSet"].create(release=legacy, scope="global", snapshot=snapshot)
    files_before = await old["PythonFile"].all().values()
    docs_before = await old["DocumentationSnapshot"].all().values()
    await executor.migrate(
        [MigrationTarget("models", "0006_auto_20261013_1914")], direction="forward"
    )
    assert await old["PythonFile"].all().values() == files_before
    await executor.migrate(direction="forward")
    # Historical and current model classes share table names; discard old SQL shapes.
    EXECUTOR_CACHE.clear()
    assert await db.PythonFile.all().values() == files_before
    native = await db.NativeRelease.get(
        extension_id=extension.name, distribution="python", version="1.0.0"
    )
    assert native.state == "published"
    mf = await db.NativeRelease.get(
        extension_id=extension.name, distribution="module_federation", version="1.0.0"
    )
    assert mf.state == "preparing", "unuploaded legacy MF must not become published"
    migrated = await db.Release.get(id=legacy.id)
    assert migrated.visible_distributions == ["python"]
    docs_after = await db.DocumentationSnapshot.all().values()
    for row in docs_after:
        assert row.pop("native_release_id") is None
    assert docs_after == docs_before, "historical snapshot identity, receipt and owner changed"
    pointer = await db.DocumentationSet.get(snapshot_id=snapshot.id)
    assert pointer.release_id == legacy.id and pointer.native_release_id is None
    for model in (
        db.DocumentationSet,
        db.DocumentationSnapshot,
        db.PythonFile,
        db.PythonDistribution,
        db.ModuleFederationDistribution,
        db.NativeRelease,
        db.Release,
        db.Extension,
        db.Namespace,
    ):
        await model.all().delete()
    print(
        "Populated pre-v2 migration preserved native bytes references "
        "and historical document receipts."
    )


async def main() -> None:
    owner_url = os.environ.get("REGISTRY_TEST_DATABASE_URL")
    if not owner_url:
        raise SystemExit(
            "Set REGISTRY_TEST_DATABASE_URL to a fresh disposable PostgreSQL instance."
        )
    await asyncio.to_thread(require_fresh_database, owner_url)
    config = database_config(owner_url)
    async with TortoiseContext() as context:
        await context.init(config=config)
        assert Tortoise.apps is not None
        assert not await MigrationAutodetector(Tortoise.apps, config["apps"]).changes(), (
            "Models changed without a checked-in migration"
        )
        executor = MigrationExecutor(Tortoise.get_connection("default"), config["apps"])
        await executor.loader.build_graph()
        await check_native_upgrade(executor)
        assert not await executor.plan(), "Migration head was not reached"
        assert not await db.Namespace.exists(), "Checks require an empty disposable database"
    await asyncio.to_thread(check_python_file_constraints, owner_url)
    url = await asyncio.to_thread(configure_runtime_login, owner_url, secrets.token_urlsafe(32))
    await asyncio.to_thread(check_runtime_permissions, url)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    os.environ.update(
        DATABASE_URL=url,
        PUBLIC_ORIGIN="http://localhost",
        DOCUMENTATION_ORIGIN_TEMPLATE="http://{snapshot}.docs.localhost",
        S3_ENDPOINT_URL=f"http://{host}:{port}",
        S3_BUCKET="registry-check",
        AWS_ACCESS_KEY_ID="testing",
        AWS_SECRET_ACCESS_KEY="testing",
    )
    app = create_app()
    try:
        async with app.router.lifespan_context(app):
            app.state.repository.artifacts.client.create_bucket(
                Bucket="registry-check", CreateBucketConfiguration={"LocationConstraint": "auto"}
            )
            token, other_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            try:
                for namespace, credential in (("check", token), ("other", other_token)):
                    await db.Namespace.create(name=namespace)
                    await db.Credential.create(
                        token_hash=hashlib.sha256(credential.encode()).hexdigest(),
                        namespace_id=namespace,
                        label="Disposable verification",
                    )
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://localhost", timeout=30
                ) as client:
                    await journey(client, token, other_token, app.state.repository.artifacts)
            finally:
                for model in (
                    db.DocumentationSet,
                    db.DocumentationSnapshot,
                    db.PythonFile,
                    db.PythonDistribution,
                    db.ModuleFederationDistribution,
                    db.NativeRelease,
                    db.Release,
                    db.Extension,
                    db.Credential,
                    db.Namespace,
                ):
                    await model.all().delete()
    finally:
        server.stop()
    print("Registry PostgreSQL migrations, transactions, HTTP and S3 checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
