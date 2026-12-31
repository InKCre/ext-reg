"""Active effects published by one running Extension."""

from __future__ import annotations

import threading
import typing
from collections.abc import Sequence
from dataclasses import dataclass

import fastapi
from app.business.peer import PeerManager
from app.business.source.main import SourceManager
from app.schemas.peer import CapabilityID
from fastapi.routing import iter_route_contexts
from starlette.routing import BaseRoute

from .base import PublicHTTPRoute as PublicHTTPRoute


class PublicHTTPRouteClaim:
    """Older Core hosts import this name. Check legacy declarations only at startup."""

    @staticmethod
    def validate(
        extension_id: str,
        declarations: tuple[PublicHTTPRoute, ...],
        routes: Sequence[BaseRoute],
    ) -> None:
        available = {
            (method, route.path)
            for route in iter_route_contexts(routes)
            for method in route.methods or ()
        }
        missing = {
            (declaration.method, f"/{extension_id}{declaration.path}")
            for declaration in declarations
        } - available
        if missing:
            raise ValueError(f"Public Extension routes were not published: {sorted(missing)}")


class ExtensionRuntimeClaimConflictError(RuntimeError):
    """Raised when another manager already owns an Extension runtime ID."""


@dataclass(frozen=True, eq=False)
class ExtensionRuntimeClaim:
    """An atomic, process-local claim for one canonical Extension runtime ID."""

    extension_id: str
    _lock = threading.Lock()
    _owners: typing.ClassVar[dict[str, ExtensionRuntimeClaim]] = {}

    @classmethod
    def acquire(cls, extension_id: str) -> ExtensionRuntimeClaim:
        with cls._lock:
            if extension_id in cls._owners:
                raise ExtensionRuntimeClaimConflictError(
                    f"Extension runtime {extension_id} already owns the canonical module"
                )
            claim = cls(extension_id)
            cls._owners[extension_id] = claim
            return claim

    def release(self) -> None:
        """A stale handle cannot withdraw a later owner's claim."""
        with self._lock:
            if self._owners.get(self.extension_id) is self:
                del self._owners[self.extension_id]


@dataclass
class ExtensionPublication:
    """The reversible effects contributed by one Extension startup.

    Imported Source and Resolver types are deliberately absent: Python type
    registration is process-monotonic, while routes and Peer inbounds are
    active effects owned by one running instance.
    """

    app: fastapi.FastAPI
    routes: tuple[BaseRoute, ...] = ()
    peer_inbounds: tuple[CapabilityID, ...] = ()
    active: bool = True

    def activate_source_types(self) -> None:
        """Synchronize the process-monotonic Source catalog."""
        SourceManager.sync_source_types()

    async def activate_source_types_async(self) -> None:
        """Synchronize the catalog through the async Host capability."""
        await SourceManager.sync_source_types_async()

    def withdraw(self) -> None:
        """Withdraw this instance's exact active effects."""
        if not self.active:
            return

        route_ids = {id(route) for route in self.routes}
        self.app.router.routes[:] = [
            route for route in self.app.router.routes if id(route) not in route_ids
        ]
        for capability in self.peer_inbounds:
            PeerManager.unregister_inbound(capability)
        self.app.openapi_schema = None
        self.active = False
