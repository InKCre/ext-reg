"""Run inside the isolated wheel environment against the Toolkit's HTTP preview output."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.request import urlopen

from inkcre_extension_runtime_core_py import (
    ExtensionEnvironmentApplicationRequiredError,
    ExtensionManager,
    ExtensionRegistryError,
)
from inkcre_extension_runtime_core_py.distribution import (
    AcquiredDistribution,
    PipDistributionConsumer,
)
from inkcre_extension_runtime_core_py.release import (
    RegistryReleaseClient,
    require_python_association,
)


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
    print("Installed Python Runtime applied the exact wheel from the preview Simple index.")


if __name__ == "__main__":
    main(sys.argv[1])
