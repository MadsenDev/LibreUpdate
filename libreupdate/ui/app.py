from __future__ import annotations

from typing import TYPE_CHECKING

from libreupdate.backends import PackageBackend
from libreupdate.ui.window import MainWindow

if TYPE_CHECKING:
    from gi.repository import Adw
    from gi.repository import Gtk


def create_app(backend: PackageBackend):
    try:
        import gi
        from gi.repository import GLib

        gi.require_version("Gtk", "4.0")
        try:
            gi.require_version("Adw", "1")
            from gi.repository import Adw

            use_adw = True
        except (ImportError, GLib.Error):
            from gi.repository import Gtk

            use_adw = False
    except ImportError as exc:
        raise RuntimeError("GTK 4 is not available in this environment") from exc

    base_app = Adw.Application if use_adw else Gtk.Application

    class LibreUpdateApp(base_app):  # type: ignore[misc]
        def __init__(self, backend_ref: PackageBackend) -> None:
            super().__init__(application_id="com.libreupdate.app")
            self._backend = backend_ref
            self._window = None

        def do_activate(self) -> None:
            if self._window is None:
                self._window = MainWindow(self, self._backend, use_adw=use_adw)
            self._window.present()

    return LibreUpdateApp(backend)
