from __future__ import annotations

import threading
import time
from typing import Iterable

from libreupdate.backends import PackageBackend
from libreupdate.models import PackageDetails, RepoInfo, SimulationResult, UpdateItem
from libreupdate.utils.command import CommandError
from libreupdate.utils.config import load_config


def _format_timestamp(epoch: int | None) -> str:
    if not epoch:
        return "never"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(epoch))


class MainWindow:
    def __init__(self, app, backend: PackageBackend, use_adw: bool = True) -> None:
        from gi.repository import Gtk, GLib

        self._gtk = Gtk
        self._glib = GLib
        self._backend = backend
        self._updates: list[UpdateItem] = []
        self._use_adw = use_adw

        if use_adw:
            from gi.repository import Adw

            self.window = Adw.ApplicationWindow(application=app)
            self._header = Adw.HeaderBar()
            self._stack = Adw.ViewStack()
        else:
            self.window = Gtk.ApplicationWindow(application=app)
            self._header = Gtk.HeaderBar()
            self._stack = Gtk.Stack()

        self.window.set_title("LibreUpdate")
        self.window.set_default_size(980, 640)

        self._refresh_button = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        self._refresh_button.set_tooltip_text("Refresh updates")
        self._refresh_button.connect("clicked", self._on_refresh_clicked)
        self._header.pack_start(self._refresh_button)

        self._status_label = Gtk.Label(label="Idle")
        self._status_label.add_css_class("dim-label")
        self._header.pack_end(self._status_label)

        self._last_checked_label = Gtk.Label(label="Last checked: --")
        self._last_checked_label.add_css_class("dim-label")
        self._header.pack_end(self._last_checked_label)

        self._stack.set_vexpand(True)
        self._stack.set_hexpand(True)

        self._build_updates_view()
        self._build_simulation_view()
        self._build_apply_view()

        self._banner_revealer = Gtk.Revealer()
        self._banner_revealer.set_reveal_child(False)
        self._banner_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self._banner_box.set_margin_top(6)
        self._banner_box.set_margin_start(12)
        self._banner_box.set_margin_end(12)
        self._banner_box.set_margin_bottom(6)
        self._banner_label = Gtk.Label(label="")
        self._banner_label.set_wrap(True)
        self._banner_label.set_xalign(0)
        self._banner_label.set_hexpand(True)
        self._banner_disable_button = Gtk.Button(label="Disable repo…")
        self._banner_disable_button.connect("clicked", self._on_disable_repo_clicked)
        self._banner_import_button = Gtk.Button(label="Import key")
        self._banner_import_button.connect("clicked", self._on_import_key_clicked)
        self._banner_retry_button = Gtk.Button(label="Retry Fedora only")
        self._banner_retry_button.connect("clicked", self._on_retry_fedora_clicked)
        self._banner_copy_button = Gtk.Button(label="Copy diagnostics")
        self._banner_copy_button.connect("clicked", self._on_copy_diagnostics_clicked)
        self._banner_spinner = Gtk.Spinner()
        self._banner_box.append(self._banner_label)
        self._banner_box.append(self._banner_disable_button)
        self._banner_box.append(self._banner_import_button)
        self._banner_box.append(self._banner_retry_button)
        self._banner_box.append(self._banner_copy_button)
        self._banner_box.append(self._banner_spinner)
        self._banner_revealer.set_child(self._banner_box)

        self._footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self._footer.set_margin_top(6)
        self._footer.set_margin_bottom(12)
        self._footer.set_margin_start(12)
        self._footer.set_margin_end(12)

        self._simulate_button = Gtk.Button(label="Preview changes")
        self._simulate_button.connect("clicked", self._on_simulate_clicked)
        self._apply_button = Gtk.Button(label="Apply updates")
        self._apply_button.add_css_class("suggested-action")
        self._apply_button.connect("clicked", self._on_apply_clicked)

        self._footer.append(self._simulate_button)
        self._footer.append(self._apply_button)

        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        container.append(self._banner_revealer)
        container.append(self._stack)
        container.append(self._footer)
        if self._use_adw:
            from gi.repository import Adw

            toolbar_view = Adw.ToolbarView()
            toolbar_view.add_top_bar(self._header)
            toolbar_view.set_content(container)
            self.window.set_content(toolbar_view)
        else:
            self.window.set_titlebar(self._header)
            self.window.set_child(container)

        self._refresh_last_checked()

    def present(self) -> None:
        self.window.present()

    def _build_updates_view(self) -> None:
        from gi.repository import Gtk

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)

        filter_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        filter_label = Gtk.Label(label="Filter:")
        filter_label.add_css_class("dim-label")
        self._filter_dropdown = Gtk.DropDown.new_from_strings(
            ["All", "Security", "System", "Applications", "Libraries"]
        )
        filter_row.append(filter_label)
        filter_row.append(self._filter_dropdown)
        root.append(filter_row)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(420)

        list_box = Gtk.ListBox()
        list_box.set_selection_mode(Gtk.SelectionMode.SINGLE)
        list_box.connect("row-selected", self._on_row_selected)
        self._list_box = list_box
        list_scroller = Gtk.ScrolledWindow()
        list_scroller.set_child(list_box)

        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        details.set_margin_start(12)

        self._detail_title = Gtk.Label(label="Select an update")
        self._detail_title.set_xalign(0)
        self._detail_title.add_css_class("title-3")

        self._detail_summary = Gtk.Label(label="")
        self._detail_summary.set_xalign(0)
        self._detail_summary.set_wrap(True)

        self._detail_description = Gtk.Label(label="")
        self._detail_description.set_xalign(0)
        self._detail_description.set_wrap(True)

        self._detail_meta = Gtk.Label(label="")
        self._detail_meta.set_xalign(0)
        self._detail_meta.add_css_class("dim-label")
        self._detail_meta.set_wrap(True)

        self._detail_cves = Gtk.Label(label="")
        self._detail_cves.set_xalign(0)
        self._detail_cves.set_wrap(True)

        self._detail_changelog = Gtk.TextView()
        self._detail_changelog.set_editable(False)
        self._detail_changelog.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        changelog_scroller = Gtk.ScrolledWindow()
        changelog_scroller.set_vexpand(True)
        changelog_scroller.set_child(self._detail_changelog)

        details.append(self._detail_title)
        details.append(self._detail_summary)
        details.append(self._detail_description)
        details.append(self._detail_meta)
        details.append(self._detail_cves)
        details.append(changelog_scroller)

        paned.set_start_child(list_scroller)
        paned.set_end_child(details)
        root.append(paned)

        self._stack.add_titled(root, "updates", "Updates")

    def _build_simulation_view(self) -> None:
        from gi.repository import Gtk

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)

        self._simulation_title = Gtk.Label(label="Preview changes")
        self._simulation_title.set_xalign(0)
        self._simulation_title.add_css_class("title-3")

        self._simulation_summary = Gtk.Label(label="")
        self._simulation_summary.set_xalign(0)
        self._simulation_summary.set_wrap(True)

        self._simulation_list = Gtk.Label(label="")
        self._simulation_list.set_xalign(0)
        self._simulation_list.set_wrap(True)

        self._simulation_log = Gtk.TextView()
        self._simulation_log.set_editable(False)
        self._simulation_log.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        log_scroller = Gtk.ScrolledWindow()
        log_scroller.set_vexpand(True)
        log_scroller.set_child(self._simulation_log)

        root.append(self._simulation_title)
        root.append(self._simulation_summary)
        root.append(self._simulation_list)
        root.append(log_scroller)

        self._stack.add_titled(root, "simulate", "Preview")

    def _build_apply_view(self) -> None:
        from gi.repository import Gtk

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)

        self._apply_title = Gtk.Label(label="Applying updates")
        self._apply_title.set_xalign(0)
        self._apply_title.add_css_class("title-3")

        self._apply_status = Gtk.Label(label="")
        self._apply_status.set_xalign(0)
        self._apply_status.set_wrap(True)

        self._apply_log = Gtk.TextView()
        self._apply_log.set_editable(False)
        self._apply_log.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        log_scroller = Gtk.ScrolledWindow()
        log_scroller.set_vexpand(True)
        log_scroller.set_child(self._apply_log)

        root.append(self._apply_title)
        root.append(self._apply_status)
        root.append(log_scroller)

        self._stack.add_titled(root, "apply", "Apply")

    def _refresh_last_checked(self) -> None:
        config = load_config()
        last_checked = config.get("dnf.last_refresh")
        self._last_checked_label.set_text(f"Last checked: {_format_timestamp(last_checked)}")

    def _on_refresh_clicked(self, _button) -> None:
        self._set_status("Refreshing metadata…")
        thread = threading.Thread(target=self._refresh_worker, daemon=True)
        thread.start()

    def _refresh_worker(self) -> None:
        try:
            self._backend.refresh_metadata()
            updates = self._backend.list_updates()
            self._glib.idle_add(self._populate_updates, updates)
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Refresh failed", exc)
        except Exception as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_generic_error, f"Refresh failed: {exc}")

    def _populate_updates(self, updates: list[UpdateItem]) -> None:
        self._updates = updates
        for child in list(self._list_box):
            self._list_box.remove(child)

        if not updates:
            row = self._gtk.ListBoxRow()
            row.set_child(self._gtk.Label(label="No updates available"))
            self._list_box.append(row)
        else:
            for item in updates:
                row = self._gtk.ListBoxRow()
                row.set_selectable(True)
                row.set_activatable(True)
                row.set_data("item", item)

                box = self._gtk.Box(orientation=self._gtk.Orientation.VERTICAL, spacing=2)
                title = self._gtk.Label(label=item.name)
                title.set_xalign(0)
                version = item.candidate_version or ""
                version_label = self._gtk.Label(label=version)
                version_label.set_xalign(0)
                version_label.add_css_class("dim-label")

                box.append(title)
                if version:
                    box.append(version_label)
                row.set_child(box)
                self._list_box.append(row)

        self._refresh_last_checked()
        self._set_status(f"{len(updates)} updates")

    def _on_row_selected(self, _list_box, row) -> None:
        if row is None:
            return
        item = row.get_data("item")
        if item is None:
            return
        self._set_status(f"Loading {item.name}…")
        thread = threading.Thread(target=self._details_worker, args=(item,), daemon=True)
        thread.start()

    def _details_worker(self, item: UpdateItem) -> None:
        try:
            details = self._backend.get_package_details(item.name)
            self._glib.idle_add(self._populate_details, item, details)
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Details failed", exc)
        except Exception as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_generic_error, f"Details failed: {exc}")

    def _populate_details(self, item: UpdateItem, details: PackageDetails) -> None:
        self._detail_title.set_text(item.name)
        self._detail_summary.set_text(details.summary or "")
        self._detail_description.set_text(details.description or "")

        meta_parts = []
        if details.homepage:
            meta_parts.append(f"Homepage: {details.homepage}")
        if details.maintainer:
            meta_parts.append(f"Maintainer: {details.maintainer}")
        if item.advisory_ids:
            meta_parts.append(f"Advisory: {', '.join(item.advisory_ids)}")
        self._detail_meta.set_text("\n".join(meta_parts))

        if item.cves:
            self._detail_cves.set_text(f"CVEs: {', '.join(item.cves)}")
        else:
            self._detail_cves.set_text("")

        buffer = self._detail_changelog.get_buffer()
        buffer.set_text(details.changelog_excerpt or "")
        self._set_status("Ready")

    def _on_simulate_clicked(self, _button) -> None:
        self._start_simulation()

    def _simulate_worker(self) -> None:
        try:
            output_lines: list[str] = []

            def on_output(line: str) -> None:
                output_lines.append(line)
                self._glib.idle_add(self._append_simulation_log, line)

            result = self._backend.simulate(self._updates, on_output=on_output)
            self._glib.idle_add(self._populate_simulation, result)
            output = "\n".join(output_lines)
            if _is_repo_issue(output):
                self._glib.idle_add(
                    self._show_output_banner,
                    "Repository issue detected",
                    output,
                )
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Simulation failed", exc)
        except Exception as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_generic_error, f"Simulation failed: {exc}")
        finally:
            self._simulation_running = False

    def _populate_simulation(self, result: SimulationResult) -> None:
        summary = (
            f"Upgrades: {len(result.upgrades)} | Installs: {len(result.installs)} "
            f"| Removals: {len(result.removals)} | Downgrades: {len(result.downgrades)}"
        )
        if result.reboot_required:
            summary += f"\nReboot required: {result.reboot_reason or 'Yes'}"
        self._simulation_summary.set_text(summary)

        lines = []
        for label, items in (
            ("Upgrades", result.upgrades),
            ("Installs", result.installs),
            ("Removals", result.removals),
            ("Downgrades", result.downgrades),
        ):
            if items:
                lines.append(f"{label}: {', '.join(items)}")
        self._simulation_list.set_text("\n\n".join(lines))

        self._stack.set_visible_child_name("simulate")
        self._set_status("Preview ready")

    def _on_apply_clicked(self, _button) -> None:
        self._set_status("Applying updates…")
        self._stack.set_visible_child_name("apply")
        self._apply_status.set_text("Applying updates. You may be prompted for authentication.")
        self._set_apply_log("")
        thread = threading.Thread(target=self._apply_worker, daemon=True)
        thread.start()

    def _apply_worker(self) -> None:
        try:
            result = self._backend.apply(self._updates)
            self._glib.idle_add(self._apply_finished, result.success, result.message, result.details)
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Apply failed", exc)
        except Exception as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_generic_error, f"Apply failed: {exc}")

    def _apply_finished(self, success: bool, message: str | None, details: str | None) -> None:
        status = message or ("Updates applied" if success else "Update failed")
        self._apply_status.set_text(status)
        self._set_apply_log(details or "")
        self._set_status(status)

    def _set_apply_log(self, text: str) -> None:
        buffer = self._apply_log.get_buffer()
        buffer.set_text(text)

    def _set_simulation_log(self, text: str) -> None:
        buffer = self._simulation_log.get_buffer()
        buffer.set_text(text)

    def _append_simulation_log(self, line: str) -> None:
        buffer = self._simulation_log.get_buffer()
        end_iter = buffer.get_end_iter()
        buffer.insert(end_iter, f"{line}\n")

    def _simulation_heartbeat(self) -> bool:
        if not getattr(self, "_simulation_running", False):
            return False
        self._append_simulation_log("…still working…")
        return True

    def _show_error_banner(self, title: str, exc: CommandError) -> None:
        output = f"{exc.result.stdout}\n{exc.result.stderr}".strip()
        summary = _summarize_error_output(output)
        self._last_error_output = _format_diagnostics(title, exc.result.args, output)
        self._last_key_url = _extract_key_url(output)
        self._banner_label.set_text(f"{title}: {summary}")
        repo_issue = _is_repo_issue(output)
        self._banner_disable_button.set_sensitive(repo_issue)
        self._banner_import_button.set_sensitive(self._last_key_url is not None)
        self._banner_retry_button.set_sensitive(True)
        self._banner_revealer.set_reveal_child(True)
        self._set_status(summary)

    def _show_generic_error(self, message: str) -> None:
        self._last_error_output = message
        self._banner_label.set_text(message)
        self._banner_disable_button.set_sensitive(False)
        self._banner_import_button.set_sensitive(False)
        self._banner_retry_button.set_sensitive(False)
        self._banner_revealer.set_reveal_child(True)
        self._set_status(message)

    def _show_output_banner(self, title: str, output: str) -> None:
        summary = _summarize_error_output(output)
        self._last_error_output = _format_diagnostics(title, ("dnf", "upgrade", "--assumeno"), output)
        self._last_key_url = _extract_key_url(output)
        self._banner_label.set_text(f"{title}: {summary}")
        self._banner_disable_button.set_sensitive(_is_repo_issue(output))
        self._banner_import_button.set_sensitive(self._last_key_url is not None)
        self._banner_retry_button.set_sensitive(True)
        self._banner_revealer.set_reveal_child(True)
        self._set_status(summary)

    def _on_copy_diagnostics_clicked(self, _button) -> None:
        text = getattr(self, "_last_error_output", "")
        if not text:
            return
        from gi.repository import Gdk

        clipboard = Gdk.Display.get_default().get_clipboard()
        if hasattr(clipboard, "set_text"):
            clipboard.set_text(text)
        else:
            clipboard.set(text)
        self._set_status("Diagnostics copied")

    def _on_disable_repo_clicked(self, _button) -> None:
        self._set_banner_busy(True, "Loading repos…")
        thread = threading.Thread(target=self._load_repos_worker, daemon=True)
        thread.start()

    def _on_import_key_clicked(self, _button) -> None:
        key_url = getattr(self, "_last_key_url", "")
        self._show_import_key_dialog(key_url)

    def _on_retry_fedora_clicked(self, _button) -> None:
        self._set_banner_busy(True, "Retrying with Fedora repos only…")
        self._stack.set_visible_child_name("simulate")
        self._simulation_summary.set_text("Retrying with Fedora repos only…")
        self._simulation_list.set_text("")
        self._set_simulation_log("Retrying with Fedora repos only…")
        self._simulation_running = True
        self._glib.timeout_add_seconds(10, self._simulation_heartbeat)
        thread = threading.Thread(target=self._retry_fedora_worker, daemon=True)
        thread.start()

    def _load_repos_worker(self) -> None:
        try:
            repos = self._backend.list_enabled_repos()
            self._glib.idle_add(self._show_disable_repo_dialog, repos)
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Repo listing failed", exc)
        finally:
            self._glib.idle_add(self._set_banner_busy, False, "")

    def _import_key_worker(self, key_url: str) -> None:
        try:
            self._backend.import_repo_key(key_url)
            self._glib.idle_add(self._set_status, "Key imported. Retrying preview…")
            self._glib.idle_add(self._start_simulation)
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Key import failed", exc)
        finally:
            self._glib.idle_add(self._set_banner_busy, False, "")

    def _retry_fedora_worker(self) -> None:
        try:
            repos = self._backend.list_enabled_repos()
            allowed = [repo.repo_id for repo in repos if _is_fedora_repo(repo)]

            def on_output(line: str) -> None:
                self._glib.idle_add(self._append_simulation_log, line)

            result = self._backend.simulate_with_repos(self._updates, allowed, on_output=on_output)
            self._glib.idle_add(self._populate_simulation, result)
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Retry failed", exc)
        finally:
            self._simulation_running = False
            self._glib.idle_add(self._set_banner_busy, False, "")

    def _show_disable_repo_dialog(self, repos: list[RepoInfo]) -> None:
        if not repos:
            self._set_status("No enabled repos found")
            return
        dialog = self._gtk.Window(title="Disable a repo", transient_for=self.window, modal=True)
        dialog.set_default_size(420, 160)

        box = self._gtk.Box(orientation=self._gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        label = self._gtk.Label(label="Choose a repo to disable:")
        label.set_xalign(0)
        string_list = self._gtk.StringList.new([f"{r.repo_id} — {r.name}" for r in repos])
        dropdown = self._gtk.DropDown.new(string_list, None)

        button_row = self._gtk.Box(orientation=self._gtk.Orientation.HORIZONTAL, spacing=6)
        disable_button = self._gtk.Button(label="Disable")
        cancel_button = self._gtk.Button(label="Cancel")
        button_row.append(disable_button)
        button_row.append(cancel_button)

        box.append(label)
        box.append(dropdown)
        box.append(button_row)
        dialog.set_child(box)

        def close_dialog(_button) -> None:
            dialog.close()

        def on_disable(_button) -> None:
            index = dropdown.get_selected()
            if index is None or index < 0:
                return
            repo_id = repos[index].repo_id
            dialog.close()
            thread = threading.Thread(target=self._disable_repo_worker, args=(repo_id,), daemon=True)
            thread.start()

        cancel_button.connect("clicked", close_dialog)
        disable_button.connect("clicked", on_disable)
        dialog.present()

    def _disable_repo_worker(self, repo_id: str) -> None:
        try:
            self._backend.disable_repo(repo_id)
            self._glib.idle_add(self._set_status, f"Disabled repo {repo_id}")
        except CommandError as exc:  # pragma: no cover - UI path
            self._glib.idle_add(self._show_error_banner, "Disable repo failed", exc)

    def _start_simulation(self) -> None:
        self._set_status("Simulating…")
        self._stack.set_visible_child_name("simulate")
        self._simulation_summary.set_text("Running simulation…")
        self._simulation_list.set_text("")
        self._set_simulation_log("Starting simulation…")
        self._simulation_running = True
        self._glib.timeout_add_seconds(10, self._simulation_heartbeat)
        thread = threading.Thread(target=self._simulate_worker, daemon=True)
        thread.start()

    def _show_import_key_dialog(self, key_url: str) -> None:
        dialog = self._gtk.Window(title="Import GPG key", transient_for=self.window, modal=True)
        dialog.set_default_size(420, 180)

        box = self._gtk.Box(orientation=self._gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        label = self._gtk.Label(label="Key URL to import:")
        label.set_xalign(0)
        entry = self._gtk.Entry()
        entry.set_text(key_url or "")
        entry.set_hexpand(True)

        button_row = self._gtk.Box(orientation=self._gtk.Orientation.HORIZONTAL, spacing=6)
        import_button = self._gtk.Button(label="Import")
        cancel_button = self._gtk.Button(label="Cancel")
        button_row.append(import_button)
        button_row.append(cancel_button)

        box.append(label)
        box.append(entry)
        box.append(button_row)
        dialog.set_child(box)

        def close_dialog(_button) -> None:
            dialog.close()

        def on_import(_button) -> None:
            url = entry.get_text().strip()
            if not url:
                return
            dialog.close()
            self._set_banner_busy(True, "Importing key…")
            thread = threading.Thread(target=self._import_key_worker, args=(url,), daemon=True)
            thread.start()

        cancel_button.connect("clicked", close_dialog)
        import_button.connect("clicked", on_import)
        dialog.present()

    def _set_status(self, message: str) -> None:
        self._status_label.set_text(message)

    def _set_banner_busy(self, busy: bool, message: str) -> None:
        self._banner_spinner.set_spinning(busy)
        if message:
            self._banner_label.set_text(message)
            self._banner_revealer.set_reveal_child(True)
            self._set_status(message)


def _summarize_error_output(output: str) -> str:
    lowered = output.lower()
    if "gpg signature verification error" in lowered or "signing key not found" in lowered:
        return "GPG key missing for a repo"
    if "failed to obtain lock" in lowered or "another app is currently holding the yum lock" in lowered:
        return "Package database is locked"
    if "conflicting requests" in lowered or "problem: package" in lowered:
        return "Dependency issues detected"
    if "cannot download" in lowered or "failed to download" in lowered or "could not resolve host" in lowered:
        return "Repository or network error"
    return "Command failed"


def _is_repo_issue(output: str) -> bool:
    lowered = output.lower()
    return "gpg signature verification error" in lowered or "signing key not found" in lowered


def _format_diagnostics(title: str, args: Iterable[str], output: str) -> str:
    args_str = " ".join(args)
    return f"{title}\nCommand: {args_str}\n\n{output.strip()}\n"


def _extract_key_url(output: str) -> str | None:
    for line in output.splitlines():
        for token in line.split():
            if token.startswith("http://") or token.startswith("https://"):
                return token
    return None


def _is_fedora_repo(repo: RepoInfo) -> bool:
    return repo.repo_id in {"fedora", "updates", "updates-testing"}
