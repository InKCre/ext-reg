"""Run inside the isolated wheel environment against the Toolkit's HTTP preview output."""

import asyncio
import json
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.request import urlopen

from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from inkcre_extension_runtime_core_py import (
    ExtensionBase,
    ExtensionEnvironmentApplicationRequiredError,
    ExtensionManager,
    ExtensionRegistryError,
    ExtensionStateConflictError,
    PublicHTTPRoute,
)
from inkcre_extension_runtime_core_py.distribution import (
    AcquiredDistribution,
    PipDistributionConsumer,
)
from inkcre_extension_runtime_core_py.release import (
    RegistryReleaseClient,
    require_python_association,
)


def check_publication(peers):
    legacy = SimpleNamespace(capability="legacy")
    shared = SimpleNamespace(capability="shared")
    declarations = Mock(return_value=(legacy, shared))

    class Probe(ExtensionBase, ext_id="probe"):
        api_dependencies = staticmethod(list)
        peer_inbounds = staticmethod(declarations)

        @classmethod
        def public_http_routes(cls):
            return (PublicHTTPRoute("GET", "/ping"),)

        @staticmethod
        def _register_apis(router):
            @router.get("/ping")
            def ping():
                return "pong"

        @staticmethod
        def route_inbounds(routes):
            for route in iter_route_contexts(routes):
                yield SimpleNamespace(capability=route.path)

    peers.register_inbound.side_effect = lambda inbound: inbound is not shared
    app = FastAPI()
    initial = list(app.routes)
    model = Mock()
    model.name = "check/probe"
    Probe.bind(model)
    Probe.on_start(app)
    assert Probe.published_peer_capabilities() == ("legacy", "/probe/ping")
    Probe.unpublish()
    assert not Probe.published_peer_capabilities() and app.routes == initial
    declarations.assert_called_once_with()
    assert [call.args[0] for call in peers.unregister_inbound.call_args_list] == [
        "legacy",
        "/probe/ping",
    ]
    Probe.release_runtime()
    # A stale legacy declaration must still roll back the entire publication.
    peers.unregister_inbound.reset_mock()
    with (
        patch.object(Probe, "public_http_routes", return_value=(PublicHTTPRoute("POST", "/ping"),)),
        TestCase().assertRaisesRegex(ValueError, "POST.*probe/ping"),
    ):
        Probe.on_start(app)
    assert app.routes == initial and not Probe.runtime_active()
    assert peers.unregister_inbound.call_count == 2
    Probe.unbind()


async def check_intent(manager, store, selection, installed):
    from inkcre_extension_runtime_core_py.publication import (
        ExtensionRuntimeClaim,
        ExtensionRuntimeClaimConflictError,
    )

    name = selection.name
    model = manager.get(name)
    model.start, model.close = Mock(), Mock()
    writes = []

    def save(peer, extension, enabled):
        assert (peer, extension) == ("check", name)
        writes.append(enabled)
        selection.enabled = enabled
        return selection

    store.set_participation_enabled.side_effect = save
    store.list_participations.return_value = [selection]
    check = TestCase()
    model.start.side_effect = RuntimeError("cannot start")
    with check.assertRaisesRegex(RuntimeError, "cannot start"):
        await manager.enable(name)
    assert selection.enabled and name not in manager.running
    model.start.side_effect = asyncio.CancelledError
    with check.assertRaises(asyncio.CancelledError):
        await manager.enable(name)
    assert selection.enabled and name not in manager.running

    model.start.side_effect = None
    await manager.startup(None)
    assert name in manager.running and writes == [True]
    active = manager.running[name]
    store.set_participation_enabled.side_effect = RuntimeError("cannot save")
    with check.assertRaisesRegex(RuntimeError, "cannot save"):
        await manager.disable(name)
    assert selection.enabled and manager.running[name] is active

    store.set_participation_enabled.side_effect = save
    model.close.side_effect = RuntimeError("cannot stop")
    with check.assertRaisesRegex(RuntimeError, "cannot stop"):
        await manager.disable(name)
    assert not selection.enabled and name in manager.running
    model.close.side_effect = None
    disabled = await manager.disable(name)
    assert disabled is selection
    assert name not in manager.running

    loop = asyncio.get_running_loop()
    for action in ("withdraw", "replace", "enable"):
        selection.enabled = action != "enable"
        selection.source_repository = None
        writes.clear()
        discovering = asyncio.Event()
        resume = threading.Event()

        def discover(*args, discovering=discovering, resume=resume):
            loop.call_soon_threadsafe(discovering.set)
            assert resume.wait(timeout=10)
            return installed

        with patch.object(AcquiredDistribution, "discover", discover):
            operation = manager.enable(name) if action == "enable" else manager.startup(None)
            pending = asyncio.create_task(operation)
            try:
                await asyncio.wait_for(discovering.wait(), timeout=5)
                if action == "enable":
                    await manager.disable(name)
                elif action == "withdraw":
                    selection.enabled = False  # Withdrawal from a different Peer.
                else:
                    selection.source_repository = "https://example.invalid/other"
            finally:
                resume.set()
            if action == "enable":
                with check.assertRaises(ExtensionStateConflictError):
                    await pending
            else:
                await pending
        assert writes == ([False] if action == "enable" else [])
        assert selection.enabled == (action == "replace") and name not in manager.running

    # A different Peer can also withdraw while a synchronous start hook is running.
    selection.enabled = True
    writes.clear()
    model.start.side_effect = lambda: setattr(selection, "enabled", False)
    await manager.startup(None)
    assert not writes and not selection.enabled and name not in manager.running
    model.start.side_effect = None

    await manager.enable(name)
    # Late cleanup from the first instance must leave its successor in control.
    active.claim.release()
    with check.assertRaises(ExtensionRuntimeClaimConflictError):
        ExtensionRuntimeClaim.acquire(active.claim.extension_id)
    model.close.side_effect = asyncio.CancelledError
    with check.assertRaises(asyncio.CancelledError):
        await manager.shutdown()
    assert selection.enabled and name not in manager.running
    model.close.side_effect = None
    await manager.startup(None)
    assert name in manager.running
    await manager.shutdown()
    assert selection.enabled and name not in manager.running


def main(origin: str) -> None:
    def read(path: str) -> bytes:
        with urlopen(origin + path, timeout=10) as response:
            return response.read()

    assert json.loads(read("/v2/extensions")) == [
        {"name": "check/catalog", "nickname": "Catalog check"}
    ]
    detail = json.loads(read("/v2/extensions/check/catalog/distributions/module_federation"))
    remote = detail["releases"][0]
    assert remote["name"] == "check/catalog" and remote["version"] == "1.10.0"
    manifest = json.loads(read(remote["module_federation"]["manifest_url"]))
    prefix = "/extensions/check/catalog/1.10.0/module-federation/"
    assert manifest["metaData"]["publicPath"] == origin + prefix
    assert read(prefix + "remoteEntry.js") == b"export const check = true;"

    name, version, host = "check/catalog", "1.2.3", "1.0.0"
    catalog = RegistryReleaseClient(origin)
    try:
        catalog.get(name, "1.10.0")
    except ExtensionRegistryError as error:
        assert "different exact Release" in str(error)
    else:
        raise AssertionError("Python Runtime accepted a Release with a different coordinate")
    release = catalog.get(name, version)
    association = require_python_association(release, host)
    selection = SimpleNamespace(name=name, distribution="python", version=version, enabled=False)
    store = Mock()
    store.get_participation.return_value = selection
    manager = ExtensionManager(
        store, {name: selection}, peer_id="check", registry_origin=origin, host_version=host
    )

    consumer = PipDistributionConsumer(origin)
    with tempfile.TemporaryDirectory(prefix="extension-download-") as directory:
        wheel = consumer.download(release, association, host, Path(directory))
        try:
            asyncio.run(manager.enable(name))
        except ExtensionEnvironmentApplicationRequiredError:
            pass
        else:
            raise AssertionError(
                "Downloading a wheel must leave the running Peer unable to enable it"
            )
        store.set_participation_enabled.assert_not_called()
        assert AcquiredDistribution.discover(name, version, host) is None

        installed = consumer.apply(wheel, release, association, host)
        assert installed.entry_point.load().marker == "preview wheel"
    # The isolated wheel environment has no Core app. Use real Runtime claims and loader.
    peers = Mock()
    with patch.dict(
        sys.modules,
        {
            "app.business.peer": SimpleNamespace(PeerManager=peers),
            "app.business.source.main": SimpleNamespace(SourceManager=Mock()),
            "app.schemas.peer": SimpleNamespace(CapabilityID=str),
        },
    ):
        check_publication(peers)
        asyncio.run(check_intent(manager, store, selection, installed))
    print("Python Runtime accepted the exact preview wheel and preserved lifecycle intent.")


if __name__ == "__main__":
    main(sys.argv[1])
