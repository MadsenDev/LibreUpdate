from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Iterable

from libreupdate.models import ApplyResult, PackageDetails, RepoInfo, SimulationResult, UpdateItem


class PackageBackend(ABC):
    @abstractmethod
    def refresh_metadata(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def list_updates(self) -> list[UpdateItem]:
        raise NotImplementedError

    @abstractmethod
    def simulate(
        self,
        update_selection: Iterable[UpdateItem],
        on_output: Callable[[str], None] | None = None,
    ) -> SimulationResult:
        raise NotImplementedError

    def simulate_with_repos(
        self,
        update_selection: Iterable[UpdateItem],
        allowed_repos: Iterable[str],
        on_output: Callable[[str], None] | None = None,
    ) -> SimulationResult:
        raise NotImplementedError

    @abstractmethod
    def apply(self, update_selection: Iterable[UpdateItem]) -> ApplyResult:
        raise NotImplementedError

    @abstractmethod
    def get_package_details(self, package_name: str) -> PackageDetails:
        raise NotImplementedError

    def list_enabled_repos(self) -> list[RepoInfo]:
        raise NotImplementedError

    def disable_repo(self, repo_id: str) -> None:
        raise NotImplementedError

    def import_repo_key(self, key_url: str) -> None:
        raise NotImplementedError

    def hold(self, package_name: str) -> None:
        raise NotImplementedError

    def unhold(self, package_name: str) -> None:
        raise NotImplementedError
