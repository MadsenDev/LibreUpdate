from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable, Iterable

from libreupdate.backends.base import PackageBackend
from libreupdate.models import (
    ApplyResult,
    ImpactLevel,
    PackageDetails,
    RepoInfo,
    RestartHint,
    SimulationResult,
    UpdateCategory,
    UpdateItem,
)
from libreupdate.utils.command import CommandError, CommandResult, run_command, run_command_stream
from libreupdate.utils.config import load_config, save_config
from libreupdate.utils.paths import cache_dir, ensure_dirs
from libreupdate.utils.privilege import wrap_privileged_command

from .parse import (
    build_advisory_package_map,
    parse_assumeno_transaction,
    parse_changelog_excerpt,
    parse_check_update,
    parse_package_info,
    parse_updateinfo_list,
)

ADVISORY_CACHE_FILENAME = "dnf_advisories.json"
RDEPENDS_CACHE_FILENAME = "dnf_rdepends.json"

CORE_REBOOT_PACKAGES = {"kernel", "kernel-core", "kernel-modules", "glibc", "systemd"}
RESTART_SERVICE_PACKAGES = {"dbus", "mesa"}
CORE_IMPACT_PACKAGES = {"kernel", "kernel-core", "kernel-modules", "glibc", "systemd"}


class DnfBackend(PackageBackend):
    def refresh_metadata(self) -> None:
        result = run_command(["dnf", "makecache", "--refresh"], timeout_s=300.0)
        if result.returncode != 0:
            raise CommandError(result)
        self._record_refresh()

    def list_updates(self) -> list[UpdateItem]:
        result = run_command(["dnf", "check-update"], timeout_s=120.0)
        if result.returncode not in (0, 100):
            raise CommandError(result)
        if result.returncode == 0:
            return []

        items = [
            UpdateItem(
                name=name,
                arch=arch,
                candidate_version=version,
                repo=repo,
            )
            for name, arch, version, repo in parse_check_update(result.stdout)
        ]

        advisory_map, advisory_type_map, cve_map = self._load_advisories()
        rdepends_cache = self._read_rdepends_cache(cache_dir() / RDEPENDS_CACHE_FILENAME)
        enriched_items: list[UpdateItem] = []
        for item in items:
            advisory_ids = tuple(advisory_map.get(item.name, []))
            category = None
            if advisory_ids:
                category = advisory_type_map.get(advisory_ids[0])
            cves = tuple({cve for advisory in advisory_ids for cve in cve_map.get(advisory, [])})
            restart_hint = _restart_hint_for(item.name)
            impact_level = self._impact_level_for(item.name, rdepends_cache)
            enriched_items.append(
                UpdateItem(
                    name=item.name,
                    arch=item.arch,
                    installed_version=item.installed_version,
                    candidate_version=item.candidate_version,
                    repo=item.repo,
                    download_size=item.download_size,
                    category=category,
                    advisory_ids=advisory_ids,
                    cves=cves,
                    restart_hint=restart_hint,
                    impact_level=impact_level,
                )
            )
        self._write_rdepends_cache(cache_dir() / RDEPENDS_CACHE_FILENAME, rdepends_cache)
        return enriched_items

    def simulate(
        self,
        update_selection: Iterable[UpdateItem],
        on_output: Callable[[str], None] | None = None,
    ) -> SimulationResult:
        args = ["dnf", "upgrade", "--assumeno"]
        packages = [item.name for item in update_selection]
        if packages:
            args.extend(packages)
        if on_output is not None:
            on_output(f"Running: {' '.join(args)}")
        result = run_command_stream(args, on_output=on_output, timeout_s=300.0)
        return _parse_simulation_result(result, on_output)

    def simulate_with_repos(
        self,
        update_selection: Iterable[UpdateItem],
        allowed_repos: Iterable[str],
        on_output: Callable[[str], None] | None = None,
    ) -> SimulationResult:
        args = ["dnf", "upgrade", "--assumeno", "--disablerepo=*"]
        repo_arg = ",".join(sorted(set(allowed_repos)))
        if repo_arg:
            args.append(f"--enablerepo={repo_arg}")
        packages = [item.name for item in update_selection]
        if packages:
            args.extend(packages)
        if on_output is not None:
            on_output(f"Running: {' '.join(args)}")
        result = run_command_stream(args, on_output=on_output, timeout_s=300.0)
        return _parse_simulation_result(result, on_output)
        if result.returncode != 0:
            combined = f"{result.stdout}\n{result.stderr}"
            if _is_no_updates_output(combined):
                return SimulationResult()
            raise CommandError(result)
        parsed = parse_assumeno_transaction(result.stdout)
        reboot_required, reboot_reason = _reboot_needed(parsed)
        return SimulationResult(
            upgrades=tuple(parsed.get("upgrades", [])),
            installs=tuple(parsed.get("installs", [])),
            removals=tuple(parsed.get("removals", [])),
            downgrades=tuple(parsed.get("downgrades", [])),
            reboot_required=reboot_required,
            reboot_reason=reboot_reason,
        )

    def apply(self, update_selection: Iterable[UpdateItem]) -> ApplyResult:
        args = ["dnf", "upgrade", "-y"]
        packages = [item.name for item in update_selection]
        if packages:
            args.extend(packages)
        result = run_command_stream(wrap_privileged_command(args))
        if result.returncode == 0:
            return ApplyResult(success=True, message="Updates applied", details=result.stdout)
        message = _map_apply_error(result.stdout) or "Update failed"
        return ApplyResult(success=False, message=message, details=result.stdout)

    def get_package_details(self, package_name: str) -> PackageDetails:
        info_result = run_command(["dnf", "info", package_name], timeout_s=60.0)
        info_output = info_result.stdout
        if info_result.returncode != 0:
            info_result = run_command(["rpm", "-qi", package_name], timeout_s=60.0)
            info_output = info_result.stdout

        info = parse_package_info(info_output)
        changelog_excerpt = self._get_changelog_excerpt(package_name)
        return PackageDetails(
            summary=info.get("Summary"),
            description=info.get("Description"),
            homepage=info.get("URL"),
            maintainer=info.get("Packager") or info.get("Vendor"),
            changelog_excerpt=changelog_excerpt,
        )

    def _get_changelog_excerpt(self, package_name: str) -> str | None:
        changelog_result = run_command(["dnf", "changelog", package_name], timeout_s=60.0)
        output = changelog_result.stdout
        if changelog_result.returncode != 0:
            changelog_result = run_command(
                ["rpm", "-q", "--changelog", package_name],
                timeout_s=60.0,
            )
            output = changelog_result.stdout
        return parse_changelog_excerpt(output)

    def list_enabled_repos(self) -> list[RepoInfo]:
        result = run_command(["dnf", "repolist", "--enabled", "-v"], timeout_s=60.0)
        if result.returncode == 0:
            return _parse_repolist_verbose(result.stdout)
        result = run_command(["dnf", "repolist", "--enabled"], timeout_s=60.0)
        if result.returncode != 0:
            raise CommandError(result)
        return _parse_repolist_simple(result.stdout)

    def disable_repo(self, repo_id: str) -> None:
        args = wrap_privileged_command(["dnf", "config-manager", "--set-disabled", repo_id])
        result = run_command(args, timeout_s=60.0)
        if result.returncode != 0:
            raise CommandError(result)

    def import_repo_key(self, key_url: str) -> None:
        args = wrap_privileged_command(["rpm", "--import", key_url])
        result = run_command(args, timeout_s=60.0)
        if result.returncode != 0:
            raise CommandError(result)

    def _record_refresh(self) -> None:
        config = load_config()
        config["dnf.last_refresh"] = int(time.time())
        save_config(config)

    def _load_advisories(
        self,
    ) -> tuple[
        dict[str, list[str]],
        dict[str, UpdateCategory | None],
        dict[str, list[str]],
    ]:
        ensure_dirs()
        cache_path = cache_dir() / ADVISORY_CACHE_FILENAME
        cache = self._read_advisory_cache(cache_path)

        list_result = run_command(["dnf", "updateinfo", "list", "--available"], timeout_s=120.0)
        if list_result.returncode != 0:
            return {}, {}, {}
        entries = parse_updateinfo_list(list_result.stdout)
        advisory_map = build_advisory_package_map(entries)

        advisory_type_map: dict[str, UpdateCategory | None] = {}
        cve_map: dict[str, list[str]] = {}
        for entry in entries:
            advisory_type_map[entry.advisory_id] = _map_update_type(entry.advisory_type)
            cached = cache.get(entry.advisory_id)
            if cached is None:
                cached = self._fetch_advisory_info(entry.advisory_id)
                cache[entry.advisory_id] = cached
            cve_map[entry.advisory_id] = cached.get("cves", [])

        self._write_advisory_cache(cache_path, cache)
        return advisory_map, advisory_type_map, cve_map

    def _fetch_advisory_info(self, advisory_id: str) -> dict[str, list[str]]:
        info_result = run_command(["dnf", "updateinfo", "info", advisory_id], timeout_s=60.0)
        if info_result.returncode != 0:
            return {"cves": []}
        cves: list[str] = []
        for line in info_result.stdout.splitlines():
            stripped = line.strip()
            if stripped.startswith("CVE"):
                for cve in stripped.split():
                    if cve.startswith("CVE-"):
                        cves.append(cve)
        return {"cves": sorted(set(cves))}

    def _read_advisory_cache(self, path: Path) -> dict[str, dict[str, list[str]]]:
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def _write_advisory_cache(self, path: Path, data: dict[str, dict[str, list[str]]]) -> None:
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

    def _read_rdepends_cache(self, path: Path) -> dict[str, dict[str, int]]:
        if not path.exists():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}

    def _write_rdepends_cache(self, path: Path, data: dict[str, dict[str, int]]) -> None:
        path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

    def _impact_level_for(self, package_name: str, cache: dict[str, dict[str, int]]):
        if package_name in CORE_IMPACT_PACKAGES:
            return ImpactLevel.HIGH
        cached = cache.get(package_name)
        if cached is None:
            count = self._rdepends_count(package_name)
            cache[package_name] = {"count": count}
        else:
            count = cached.get("count", 0)
        if count >= 50:
            return ImpactLevel.HIGH
        if count >= 10:
            return ImpactLevel.MEDIUM
        return ImpactLevel.LOW

    def _rdepends_count(self, package_name: str) -> int:
        result = run_command(
            ["dnf", "repoquery", "--installed", "--whatrequires", package_name],
            timeout_s=60.0,
        )
        if result.returncode != 0:
            return 0
        names = set()
        for line in result.stdout.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            name, _arch = stripped.rsplit(".", 1) if "." in stripped else (stripped, None)
            names.add(name)
        return len(names)


def _map_update_type(update_type: str | None) -> UpdateCategory | None:
    if update_type == "security":
        return UpdateCategory.SECURITY
    if update_type == "bugfix":
        return UpdateCategory.BUGFIX
    if update_type == "enhancement":
        return UpdateCategory.ENHANCEMENT
    return None


def _restart_hint_for(package_name: str) -> RestartHint:
    if _needs_reboot(package_name):
        return RestartHint.REBOOT
    if package_name in RESTART_SERVICE_PACKAGES:
        return RestartHint.SERVICE
    return RestartHint.NONE


def _needs_reboot(package_name: str) -> bool:
    if package_name.startswith("kernel"):
        return True
    return package_name in CORE_REBOOT_PACKAGES


def _reboot_needed(parsed: dict[str, list[str]]) -> tuple[bool, str | None]:
    packages = set(parsed.get("upgrades", [])) | set(parsed.get("installs", []))
    for package in packages:
        if _needs_reboot(package):
            return True, f"{package} update requires reboot"
    return False, None


def _map_apply_error(output: str) -> str | None:
    lowered = output.lower()
    if "another app is currently holding the yum lock" in lowered or "failed to obtain lock" in lowered:
        return "Package database is locked"
    if "conflicting requests" in lowered or "problem: package" in lowered:
        return "Dependency issues detected"
    if "cannot download" in lowered or "failed to download" in lowered or "could not resolve host" in lowered:
        return "Repository or network error"
    if "authorization" in lowered or "not authorized" in lowered or "authentication" in lowered:
        return "Authorization was cancelled or failed"
    return None


def _is_no_updates_output(output: str) -> bool:
    lowered = output.lower()
    return "nothing to do" in lowered or "no packages marked for upgrade" in lowered


def _parse_repolist_verbose(output: str) -> list[RepoInfo]:
    repos: list[RepoInfo] = []
    current_id: str | None = None
    current_name: str | None = None
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("Repo-id"):
            current_id = stripped.split(":", 1)[1].strip()
            continue
        if stripped.startswith("Repo-name"):
            current_name = stripped.split(":", 1)[1].strip()
        if current_id and current_name:
            repos.append(RepoInfo(repo_id=current_id, name=current_name))
            current_id = None
            current_name = None
    return repos


def _parse_repolist_simple(output: str) -> list[RepoInfo]:
    repos: list[RepoInfo] = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        lowered = stripped.lower()
        if lowered.startswith("repo id") or lowered.startswith("repolist"):
            continue
        if stripped.startswith("Last metadata expiration check"):
            continue
        parts = stripped.split()
        if len(parts) < 2:
            continue
        repo_id = parts[0]
        name = " ".join(parts[1:])
        repos.append(RepoInfo(repo_id=repo_id, name=name))
    return repos


def _parse_simulation_result(result: CommandResult, on_output: Callable[[str], None] | None) -> SimulationResult:
    if result.returncode != 0:
        combined = f"{result.stdout}\n{result.stderr}"
        if _is_no_updates_output(combined):
            return SimulationResult()
        raise CommandError(result)
    parsed = parse_assumeno_transaction(result.stdout)
    reboot_required, reboot_reason = _reboot_needed(parsed)
    return SimulationResult(
        upgrades=tuple(parsed.get("upgrades", [])),
        installs=tuple(parsed.get("installs", [])),
        removals=tuple(parsed.get("removals", [])),
        downgrades=tuple(parsed.get("downgrades", [])),
        reboot_required=reboot_required,
        reboot_reason=reboot_reason,
    )
