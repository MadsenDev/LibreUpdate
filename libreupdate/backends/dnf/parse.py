from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class UpdateInfoEntry:
    advisory_id: str
    advisory_type: str | None
    packages: tuple[str, ...]


def parse_check_update(output: str) -> list[tuple[str, str | None, str | None, str | None]]:
    updates: list[tuple[str, str | None, str | None, str | None]] = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("Last metadata expiration check"):
            continue
        if stripped.startswith("Obsoleting Packages"):
            break
        parts = stripped.split()
        if len(parts) < 3:
            continue
        name_arch = parts[0]
        version = parts[1]
        repo = parts[2]
        name, arch = _split_name_arch(name_arch)
        updates.append((name, arch, version, repo))
    return updates


def parse_updateinfo_list(output: str) -> list[UpdateInfoEntry]:
    entries: list[UpdateInfoEntry] = []
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split()
        if len(parts) < 3:
            continue
        advisory_id = parts[0]
        advisory_type = parts[1].lower()
        packages = tuple(parts[2:])
        entries.append(UpdateInfoEntry(advisory_id, advisory_type, packages))
    return entries


def build_advisory_package_map(entries: list[UpdateInfoEntry]) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = defaultdict(list)
    for entry in entries:
        for pkg in entry.packages:
            name, _arch = _split_name_arch(pkg)
            mapping[name].append(entry.advisory_id)
    return mapping


def parse_package_info(output: str) -> dict[str, str]:
    data: dict[str, str] = {}
    description_lines: list[str] = []
    in_description = False
    for line in output.splitlines():
        if not line.strip():
            if in_description and description_lines:
                description_lines.append("")
            continue
        if line.startswith(" ") or line.startswith("\t"):
            if in_description:
                description_lines.append(line.strip())
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key.lower() == "description":
            in_description = True
            if value:
                description_lines.append(value)
            continue
        if in_description:
            in_description = False
        data[key] = value
    if description_lines:
        data["Description"] = "\n".join(description_lines).strip()
    return data


def parse_changelog_excerpt(output: str, max_entries: int = 5) -> str | None:
    entries: list[str] = []
    current: list[str] = []
    for line in output.splitlines():
        if line.startswith("*") and current:
            entries.append("\n".join(current).rstrip())
            current = []
        if line.strip() == "":
            if current:
                current.append("")
            continue
        current.append(line.rstrip())
        if len(entries) >= max_entries:
            break
    if current and len(entries) < max_entries:
        entries.append("\n".join(current).rstrip())
    if not entries:
        return None
    return _highlight_changelog("\n\n".join(entries))


def parse_assumeno_transaction(output: str) -> dict[str, list[str]]:
    sections = {
        "upgrades": {"Upgraded:", "Upgrading:"},
        "installs": {"Installed:", "Installing:"},
        "removals": {"Removed:", "Erased:", "Erasing:"},
        "downgrades": {"Downgraded:", "Downgrading:"},
    }
    current_key: str | None = None
    results = {"upgrades": [], "installs": [], "removals": [], "downgrades": []}

    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        header_match = _match_section_header(stripped, sections)
        if header_match:
            current_key = header_match
            continue
        if current_key is None:
            continue
        if stripped.startswith("Transaction Summary"):
            current_key = None
            continue
        parts = stripped.split()
        if not parts:
            continue
        name, _arch = _split_name_arch(parts[0])
        results[current_key].append(name)
    return results


def _match_section_header(line: str, sections: dict[str, set[str]]) -> str | None:
    for key, headers in sections.items():
        if line in headers:
            return key
    return None


def _split_name_arch(name_arch: str) -> tuple[str, str | None]:
    if "." not in name_arch:
        return name_arch, None
    name, arch = name_arch.rsplit(".", 1)
    return name, arch


def _highlight_changelog(text: str) -> str:
    highlights = []
    cve_pattern = re.compile(r"CVE-\d{4}-\d+")
    keywords = ("security", "fix", "crash", "regression")
    for line in text.splitlines():
        if cve_pattern.search(line):
            highlights.append(f"[CVE] {line}")
            continue
        lowered = line.lower()
        if any(keyword in lowered for keyword in keywords):
            highlights.append(f"[!] {line}")
            continue
        highlights.append(line)
    return "\n".join(highlights)
