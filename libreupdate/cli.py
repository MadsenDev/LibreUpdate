from __future__ import annotations

import logging

from libreupdate.backends.dnf import DnfBackend
from libreupdate.ui import create_app
from libreupdate.utils.logging_setup import setup_logging
from libreupdate.utils.paths import ensure_dirs


def main() -> None:
    setup_logging()
    ensure_dirs()
    logging.getLogger(__name__).info("LibreUpdate bootstrap initialized")
    app = create_app(DnfBackend())
    app.run([])


if __name__ == "__main__":
    main()
