# LibreUpdate

LibreUpdate is a native Linux update manager that explains what will change before it applies anything. It targets Fedora/DNF first and keeps everything local and transparent.

## Status

Early prototype. Core backend flows are implemented (refresh, list, details, simulate, apply), and a minimal GTK/libadwaita UI exists. Expect rough edges and missing polish.

## Features (current)

- Refresh DNF metadata
- List available updates
- Per-package details (dnf info + changelog excerpt)
- Simulation preview (dnf upgrade --assumeno)
- Apply updates via Polkit (pkexec)
- Basic repo/GPG error banner with in-app fixes:
  - Import repo key
  - Disable repo
  - Retry with Fedora-only repos
  - Copy diagnostics

## Requirements

- Fedora (DNF)
- Python 3
- GTK 4 + libadwaita (PyGObject)
- pkexec (Polkit)

Fedora packages:

```bash
sudo dnf install python3-gobject gtk4 libadwaita
```

## Run

From the repo root:

```bash
./run-libreupdate
```

If that fails, you can also use:

```bash
PYTHONPATH=. python3 -m libreupdate
```

## Troubleshooting

- **GPG key errors**: The UI will show a banner with an "Import key" button and a repo disable option.
- **No updates shown**: Try `sudo dnf makecache --refresh` and rerun the preview.
- **Repo issues**: Use "Retry Fedora only" to ignore third-party repos temporarily.

## Project layout

- `libreupdate/` core package
- `libreupdate/backends/` backend interfaces and DNF backend
- `libreupdate/models/` data models
- `libreupdate/ui/` GTK/libadwaita UI
- `libreupdate/utils/` helpers (paths, logging, command runner)
- `data/polkit/` Polkit policy stub

## Roadmap

See `TODO.md` for the full checklist. Key next steps:

- Improve UI list rows (badges, impact indicators)
- Progress UI for apply/simulation
- Better error parsing and recovery flows
- Packaging/desktop integration

## Notes

This is a local-first tool. It does not run as a daemon, does not phone home, and only escalates privileges for applying updates.
