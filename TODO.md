# LibreUpdate (Fedora/DNF) – Extensive TODO List

## Phase 0: Scope and Decisions (stop future you from suffering)

* [ ] Define v1 target: **Fedora Workstation (DNF5/DNF4 compatibility TBD)**
* [ ] Decide UI toolkit:

  * [ ] **GTK 4 + libadwaita**
* [ ] Decide packaging target(s):

  * [ ] Flatpak (recommended)
  * [ ] RPM (optional later)
* [ ] Decide command strategy:

  * [ ] Shell out to `dnf`/`rpm` (v1, simpler)
  * [ ] Optional later: python bindings (more complex)
* [ ] Define update types you’ll support in v1:

  * [ ] System packages (DNF/RPM)
  * [ ] Advisories (security/bugfix/enhancement) if available
  * [ ] Flatpaks visibility (read-only, optional)

---

## Phase 1: Repo Skeleton + Tooling

* [x] Create Python project structure:

  * [x] `libreupdate/`
  * [x] `libreupdate/backends/`
  * [x] `libreupdate/backends/dnf/`
  * [x] `libreupdate/models/`
  * [x] `libreupdate/ui/`
  * [x] `libreupdate/utils/`
* [x] Add logging (file + console)
* [x] Add simple config store:

  * [x] `~/.config/libreupdate/config.json`
* [x] Add caching dir:

  * [x] `~/.cache/libreupdate/`
* [x] Add a “run command safely” helper:

  * [x] timeout
  * [x] capture stdout/stderr
  * [x] exit code handling
  * [x] locale forcing (set `LC_ALL=C` to make parsing stable)

---

## Phase 2: Core Models (keep UI dumb)

* [x] `UpdateItem` model:

  * [x] name
  * [x] arch
  * [x] installed_version
  * [x] candidate_version
  * [x] repo/source
  * [x] download_size (if available)
  * [x] type/category (security/bugfix/enhancement/system/app/library/kernel)
  * [x] advisory_id(s) (if available)
  * [x] cves (list)
  * [x] restart_hint (none/service/reboot)
  * [x] impact_level (low/med/high)
* [x] `UpdatePlan` model:

  * [x] selected updates
  * [x] excluded updates
  * [x] transaction summary
* [x] `SimulationResult` model:

  * [x] upgrades
  * [x] installs
  * [x] removals
  * [x] downgrades (rare, but handle)
  * [x] kept_back/blocked
  * [x] disk delta (optional)
  * [x] reboot_required flag + reason
* [x] `PackageDetails` model:

  * [x] summary
  * [x] description
  * [x] homepage (if found)
  * [x] maintainer/packager (if available)
  * [x] changelog_excerpt
  * [x] files_changed (optional, later)

---

## Phase 3: Backend Interface + DNF Backend Stub

* [x] Define `PackageBackend` interface:

  * [x] `refresh_metadata()`
  * [x] `list_updates() -> list[UpdateItem]`
  * [x] `simulate(update_selection) -> SimulationResult`
  * [x] `apply(update_selection) -> ApplyResult`
  * [x] `get_package_details(pkg) -> PackageDetails`
  * [x] `hold(pkg)` / `unhold(pkg)` (optional v1.1)
* [x] Implement `DnfBackend` skeleton with mocked returns
* [x] Wire UI to backend interface early (so you don’t build in a vacuum)

---

## Phase 4: DNF Refresh + Update Discovery (real data)

### Refresh metadata

* [x] Implement refresh using one of:

  * [x] `dnf makecache --refresh`
  * [ ] OR `dnf check-update --refresh`
* [ ] Capture and store:

  * [x] last refresh time
  * [ ] network/repo errors
  * [ ] partial repo failures

### List updates

* [x] Implement update listing:

  * [x] Prefer: `dnf check-update` parsing
  * [ ] Alternative: `dnf upgrade --assumeno` and parse transaction summary
* [ ] Parse into structured `UpdateItem`s:

  * [x] package NEVRA-ish data (name/arch/version/repo)
  * [ ] installed vs candidate version (DNF output varies)
* [x] Handle exit codes correctly:

  * [ ] `0` = no updates
  * [ ] `100` = updates available (common DNF convention)
  * [ ] others = error

---

## Phase 5: Advisory + Security Metadata (Fedora’s secret weapon)

This is where Fedora can be *better* than APT.

* [x] Add advisory query support:

  * [x] `dnf updateinfo list --available`
  * [x] `dnf updateinfo info <ADVISORY>`
* [x] Map advisories to packages:

  * [x] advisory id (FEDORA-YYYY-XXXXXXX)
  * [x] type: security/bugfix/enhancement
  * [x] CVEs listed (when present)
* [x] Mark updates as **Security** when advisory type is security
* [x] Cache advisory lookups to avoid slow repeated calls

---

## Phase 6: Package Details (info that humans want)

### Basic info

* [x] Implement `dnf info <pkg>`
* [ ] Fallback for installed packages:

  * [x] `rpm -qi <pkg>`

### Changelog

* [x] Implement changelog retrieval:

  * [x] `dnf changelog <pkg>`
  * [x] Fallback: `rpm -q --changelog <pkg>` (installed)
* [x] Extract a readable excerpt (latest N entries)
* [x] Highlight:

  * [x] CVE patterns (`CVE-\d{4}-\d+`)
  * [x] “security”, “fix”, “crash”, “regression” keywords (lightweight)

---

## Phase 7: Simulation Engine (dry-run without lies)

* [x] Implement simulation using:

  * [x] `dnf upgrade --assumeno`
  * [ ] optionally include `--refresh` when user requests
* [x] Parse simulation output into:

  * [x] upgrades
  * [x] installs
  * [x] removals
  * [x] downgrades
* [ ] Hard stop warning rules:

  * [ ] any removals => big warning banner
  * [ ] any downgrades => warning
  * [ ] kernel + systemd + glibc updates => reboot hint

---

## Phase 8: Restart/Reboot Detection (don’t guess too hard)

* [x] Add heuristic reboot detection:

  * [x] kernel packages (`kernel*`, `kernel-core`, `kernel-modules`)
  * [x] glibc, systemd, dbus, mesa (optional “restart recommended”)
* [ ] Optional stronger detection:

  * [ ] integrate `needs-restarting` (from `dnf-utils`/`yum-utils` depending)
  * [ ] or `dnf repoquery --whatrequires` for impact estimation
* [x] Show reboot banner only when confident, otherwise “restart may be required”

---

## Phase 9: Impact Scoring (useful, not perfect)

* [x] Compute reverse dependency count (approximate):

  * [x] `dnf repoquery --installed --whatrequires <pkg>`
* [x] Assign impact level:

  * [x] High: core components (glibc/systemd/kernel) OR high rdepends
  * [x] Medium: shared libs with moderate rdepends
  * [x] Low: leaf apps
* [x] Cache rdepends results (they’re slow)

---

## Phase 10: Privilege Handling with Polkit

* [ ] Keep app unprivileged by default
* [x] Define polkit action for “apply updates”
* [x] Implement privileged runner:

  * [x] call `dnf upgrade -y` with selection (see below)
* [ ] Handle:

  * [ ] auth success
  * [ ] auth cancel
  * [ ] auth timeout
* [ ] Never run UI as root

---

## Phase 11: Applying Updates (transaction execution)

### Selection support (v1 may be “all updates”)

* [ ] v1 simplest:

  * [x] “Apply all available updates”
* [ ] v1.1 selective updates:

  * [x] apply only selected packages
  * [ ] apply security-only (via updateinfo)
* [ ] Implement apply:

  * [x] `dnf upgrade -y` (all)
  * [x] `dnf upgrade -y <pkg1> <pkg2>` (selected)
  * [ ] security-only: `dnf upgrade -y --security` (if supported in your Fedora version) OR resolve via advisory packages list

### Progress reporting

* [ ] Stream output live into UI
* [ ] Show:

  * [ ] downloading
  * [ ] transaction check
  * [ ] transaction test
  * [ ] running transaction
* [x] Properly surface failures:

  * [x] dependency issues
  * [x] locked db
  * [x] repo errors

---

## Phase 12: UI Implementation (GTK 4 + libadwaita)

### App shell

* [x] Main window with header bar:

  * [x] Refresh
  * [x] Last checked
  * [x] Status indicator
* [x] Split view:

  * [x] left: update list
  * [x] right: details panel/drawer

### Update list view

* [x] Filters:

  * [x] All
  * [x] Security
  * [x] System
  * [x] Applications
  * [x] Libraries (collapsed by default)
* [ ] Grouping headers with counts
* [x] Row content:

  * [x] name
  * [ ] version change
  * [ ] badge (Security / Kernel / etc.)
  * [ ] impact indicator
* [ ] Multi-select support (optional v1.1)

### Details panel

* [x] Overview block
* [x] Advisory block (if available)
* [x] CVE list (if available)
* [x] Changelog excerpt
* [ ] Impact summary + rdepends count

### Simulation screen

* [x] “Preview changes” view:

  * [x] upgrades
  * [x] installs
  * [ ] removals (red banner)
  * [x] reboot notice
* [ ] Confirm button gated behind preview completion

### Apply flow UI

* [x] progress dialog / page
* [x] output log view
* [x] completion summary

---

## Phase 13: Performance + Caching (so it doesn’t feel sluggish)

* [ ] Cache:

  * [ ] package details
  * [ ] changelog excerpts
  * [ ] advisory lookups
  * [ ] reverse dependencies
* [ ] Background load details only on selection
* [ ] Debounce refresh spamming
* [ ] Avoid blocking the GTK main thread (async subprocess handling)

---

## Phase 14: Error Handling + Recovery UX

* [x] Friendly error banners:

  * [x] repo unreachable
  * [ ] metadata corruption
  * [x] transaction failed
* [x] “Copy diagnostics” button (logs + key command outputs)
* [x] Detect and message common issues:

  * [x] “Another package manager is running”
  * [x] “RPM DB locked”
  * [x] “Broken dependencies detected”

---

## Phase 15: Flatpak Awareness (optional but nice)

* [ ] Detect flatpak updates:

  * [ ] `flatpak remote-ls --updates` or `flatpak update --assumeno`
* [ ] Show in separate group/tab (read-only v1)
* [ ] v1.5: allow applying flatpak updates too (separate transaction)

---

## Phase 16: Packaging + Desktop Integration

* [ ] App icon + name
* [ ] `.desktop` file
* [ ] AppStream metadata
* [ ] Flatpak manifest:

  * [ ] permissions for running dnf (careful, might need host access)
* [ ] RPM spec (optional)
* [ ] Polkit policy install

Note: Flatpak + system package management can be awkward due to sandboxing. RPM packaging may be the cleanest “real” Fedora integration.

---

## Phase 17: Testing Strategy (Fedora-first)

* [ ] Unit tests for parsers:

  * [ ] `dnf check-update` output samples
  * [ ] `dnf upgrade --assumeno` output samples
  * [ ] advisory outputs
* [ ] Manual testing scenarios:

  * [ ] no updates available
  * [ ] security updates available
  * [ ] removal proposed (force scenario)
  * [ ] repo failure / offline
  * [ ] locked RPM DB
  * [ ] kernel update => reboot notice

---

## Phase 18: v1 Release Checklist

* [ ] “Refresh → List → Details → Simulate → Apply” works end-to-end
* [ ] Polkit works (and doesn’t break if cancelled)
* [ ] No UI freezes on long operations
* [ ] Errors are readable
* [ ] Logs exist and help debugging
* [ ] Ship

---

## v1 Suggested “Minimum That Matters”

If you want the lean version that still feels like a real product:

* [ ] Refresh (makecache)
* [ ] List updates
* [ ] Per-package details (dnf info + changelog)
* [ ] Simulate (assumeno)
* [ ] Apply all updates (polkit)
* [ ] Reboot hint for kernel updates

Everything else is polish or v1.1.
