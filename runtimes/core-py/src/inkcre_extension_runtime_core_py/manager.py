"""Core-specific Extension orchestration with local-first enable."""

from __future__ import annotations

import asyncio
import logging
import typing
from collections import defaultdict
from dataclasses import dataclass, field

from .base import ExtensionBase
from .contracts import PythonReleaseDescriptor, ReleaseState
from .distribution import AcquiredDistribution
from .errors import (
    ExtensionCompatibilityError,
    ExtensionEnvironmentApplicationRequiredError,
    ExtensionNotInstalledError,
    ExtensionStateConflictError,
)
from .modules import DistributionModules
from .release import RegistryReleaseClient, require_python_association, validate_coordinate

if typing.TYPE_CHECKING:
    from .publication import ExtensionRuntimeClaim

logger = logging.getLogger(__name__)


@dataclass
class RunningExtension:
    model: typing.Any
    association: PythonReleaseDescriptor | None
    acquired: AcquiredDistribution
    extension_class: type[ExtensionBase]
    claim: ExtensionRuntimeClaim


@dataclass
class _Lifecycle:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    revision: int = 0


def _coordinate(selection: typing.Any) -> tuple[str | None, str, str | None]:
    return selection.distribution, selection.version, getattr(selection, "source_repository", None)


class ParticipationStore(typing.Protocol):
    def list_participations(self, peer_id: str) -> typing.Iterable[typing.Any]: ...
    def get_participation(self, peer_id: str, name: str) -> typing.Any: ...
    def select_participation(
        self, peer_id: str, name: str, distribution: str, version: str
    ) -> typing.Any: ...
    def set_participation_enabled(self, peer_id: str, name: str, enabled: bool) -> typing.Any: ...
    def remove_participation(self, peer_id: str, name: str) -> None: ...


class ExtensionManager:
    def __init__(
        self,
        store: ParticipationStore,
        models: typing.Any,
        *,
        peer_id: str,
        registry_origin: str,
        host_version: str,
    ) -> None:
        self.store = store
        self.models = models
        self.peer_id = peer_id
        self.registry_origin = registry_origin
        self.host_version = host_version
        self.running: dict[str, RunningExtension] = {}
        self._lifecycles: defaultdict[str, _Lifecycle] = defaultdict(_Lifecycle)
        self.fastapi_app: typing.Any = None

    def list(self) -> tuple[typing.Any, ...]:
        return tuple(self.models.list())

    def get(self, name: str) -> typing.Any:
        validate_coordinate(name)
        model = self.models.get(name)
        if model is None:
            raise ExtensionNotInstalledError(f"{name} is not installed")
        return model

    def install(self, name: str, version: str) -> typing.Any:
        validate_coordinate(name, version)
        release = RegistryReleaseClient(self.registry_origin).get(name, version)
        if release.state is not ReleaseState.published:
            raise ExtensionCompatibilityError("Release is not published")
        require_python_association(release, self.host_version)
        return self.store.select_participation(self.peer_id, name, "python", version)

    def uninstall(self, name: str) -> None:
        if name in self.running:
            raise ExtensionStateConflictError("Cannot remove a running participation")
        self.store.remove_participation(self.peer_id, name)

    def update_config(self, name: str, config: dict[str, typing.Any]) -> typing.Any:
        running = self.running.get(name)
        if running is None:
            return self.get(name).update_config(config)
        running.extension_class.update_config(config)
        return self.get(name)

    async def enable(self, name: str, peer: typing.Any = None) -> typing.Any:
        return await self._activate(name, restore=False)

    async def _activate(self, name: str, *, restore: bool) -> typing.Any:
        model = self.get(name)
        selection = self.store.get_participation(self.peer_id, name)
        if selection is None:
            raise ExtensionNotInstalledError(f"{name} is not selected for this Peer")
        if restore and not selection.enabled:
            return selection
        if selection.distribution is None:
            release = RegistryReleaseClient(self.registry_origin).get(name, selection.version)
            require_python_association(release, self.host_version)
            if not restore:
                selection = self.store.select_participation(
                    self.peer_id, name, "python", selection.version
                )
        elif selection.distribution != "python":
            raise ExtensionCompatibilityError("Selected distribution cannot run in this Peer")

        lifecycle = self._lifecycles[name]
        revision = lifecycle.revision
        coordinate = _coordinate(selection)
        was_enabled = selection.enabled
        running = self.running.get(name)
        if running is not None:
            if running.acquired.record.version != selection.version:
                raise ExtensionStateConflictError("A different Extension version is running")
            acquired = running.acquired
        else:
            acquired = await asyncio.to_thread(
                AcquiredDistribution.discover, name, selection.version, self.host_version
            )
            if acquired is None:
                raise ExtensionEnvironmentApplicationRequiredError(
                    "Applying this Python distribution requires a stopped Peer and a new process"
                )

        async with lifecycle.lock:
            current = self.store.get_participation(self.peer_id, name)
            if (
                lifecycle.revision != revision
                or current is None
                or _coordinate(current) != coordinate
                or (was_enabled and not current.enabled)
            ):
                if restore:
                    return current
                raise ExtensionStateConflictError("Extension selection changed during discovery")
            if not restore and not current.enabled:
                current = self.store.set_participation_enabled(self.peer_id, name, True)
            if name in self.running:
                return current
            running = await self._start(model, None, acquired)
            try:
                current = self.store.get_participation(self.peer_id, name)
                if current is not None and current.enabled and _coordinate(current) == coordinate:
                    return current
            except Exception:
                await self._force_stop(running)
                raise
            await self._force_stop(running)
            if not restore:
                raise ExtensionStateConflictError("Extension selection changed during startup")
            return current

    async def _start(
        self,
        model: typing.Any,
        association: PythonReleaseDescriptor | None,
        acquired: AcquiredDistribution,
    ) -> RunningExtension:
        from .publication import ExtensionRuntimeClaim, ExtensionRuntimeClaimConflictError

        runtime_id = model.name.partition("/")[2]
        entry_point = acquired.record.python.entry_point
        if entry_point.name.replace("_", "-") != runtime_id:
            raise ExtensionCompatibilityError(
                "Python entry point does not represent the installed Extension identity"
            )
        modules = DistributionModules(acquired)
        try:
            claim = ExtensionRuntimeClaim.acquire(runtime_id)
        except ExtensionRuntimeClaimConflictError as error:
            raise ExtensionStateConflictError(str(error)) from error
        extension_class: type[ExtensionBase] | None = None
        try:
            extension_class = modules.load(ExtensionBase)
            extension_class.bind(model)
            extension_class.on_start(self.fastapi_app)
            modules.assert_origins()
        except Exception:
            if extension_class is not None:
                try:
                    await extension_class.on_close()
                except Exception:
                    logger.exception(
                        "Extension %s on_close failed after startup failure", model.name
                    )
                cleanup = (
                    ("unpublish", extension_class.unpublish),
                    ("unbind", extension_class.unbind),
                    ("runtime release", extension_class.release_runtime),
                )
                for operation, action in cleanup:
                    try:
                        action()
                    except Exception:
                        logger.exception(
                            "Extension %s %s failed after startup failure",
                            model.name,
                            operation,
                        )
            claim.release()
            raise
        running = RunningExtension(model, association, acquired, extension_class, claim)
        self.running[model.name] = running
        return running

    async def disable(self, name: str, peer: typing.Any = None) -> typing.Any:
        self.get(name)
        selection = self.store.set_participation_enabled(self.peer_id, name, False)
        lifecycle = self._lifecycles[name]
        # Revoke a pending enable even if discovery began with enabled already false.
        lifecycle.revision += 1
        async with lifecycle.lock:
            if running := self.running.get(name):
                await self._stop(running)
        return selection

    async def _stop(self, running: RunningExtension) -> None:
        await running.extension_class.on_close()
        running.extension_class.unpublish()
        running.extension_class.unbind()
        running.extension_class.release_runtime()
        running.claim.release()
        self.running.pop(running.model.name, None)

    async def _force_stop(self, running: RunningExtension) -> None:
        try:
            await running.extension_class.on_close()
        except Exception:
            logger.exception("Extension %s on_close failed during cleanup", running.model.name)
        cleanup = (
            ("unpublish", running.extension_class.unpublish),
            ("unbind", running.extension_class.unbind),
            ("runtime release", running.extension_class.release_runtime),
            ("claim release", running.claim.release),
        )
        for operation, action in cleanup:
            try:
                action()
            except Exception:
                logger.exception(
                    "Extension %s %s failed during cleanup", running.model.name, operation
                )
        self.running.pop(running.model.name, None)

    async def startup(self, app: typing.Any, peer: typing.Any = None) -> None:
        self.fastapi_app = app
        # A shutdown while discovering one wheel also revokes the rest of this batch.
        pending = {
            row.name: self._lifecycles[row.name].revision
            for row in self.store.list_participations(self.peer_id)
            if row.enabled
        }
        for name, revision in pending.items():
            if self._lifecycles[name].revision != revision:
                continue
            try:
                await self._activate(name, restore=True)
            except Exception:
                logger.exception("Extension %s failed to start", name)

    async def shutdown(self) -> None:
        for lifecycle in self._lifecycles.values():
            lifecycle.revision += 1
        for name in reversed(tuple(self.running)):
            async with self._lifecycles[name].lock:
                if running := self.running.get(name):
                    await self._force_stop(running)
