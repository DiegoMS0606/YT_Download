"""Consulta de versiones; las actualizaciones se instalan mediante Inno Setup."""

import logging
import webbrowser
from tkinter import messagebox

import requests
from packaging.version import Version

from version import VERSION

logger = logging.getLogger(__name__)

RELEASES_API = "https://api.github.com/repos/DiegoMS0606/YT_Download/releases/latest"
RELEASES_PAGE = "https://github.com/DiegoMS0606/YT_Download/releases/latest"


def check_for_updates() -> str | None:
    """Devuelve una versión estable superior, sin descargar ni ejecutar archivos."""
    try:
        response = requests.get(RELEASES_API, timeout=5)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
            return None

        latest = Version(data["tag_name"].removeprefix("v"))
        current = Version(VERSION)

        if latest.is_prerelease or latest.is_devrelease:
            return None

        if latest > current:
            logger.info("Nueva versión disponible: %s (actual: %s)", latest, current)
            return str(latest)

        logger.info("No hay una versión estable más reciente.")
    except Exception as error:
        # GitHub o la red no deben impedir que se inicie la aplicación.
        logger.warning("No se pudo comprobar la actualización: %s", error)

    return None


def offer_update(parent) -> None:
    """Solicita confirmación antes de abrir la página oficial de versiones."""
    latest = check_for_updates()
    if latest is None:
        return

    if messagebox.askyesno(
        "Actualización disponible",
        f"Está disponible la versión {latest}.\n\n"
        "¿Quieres abrir la página de descargas para obtener el instalador?",
        parent=parent,
    ):
        try:
            if not webbrowser.open(RELEASES_PAGE):
                logger.warning("No se pudo abrir la página de actualizaciones.")
        except Exception as error:
            logger.warning("No se pudo abrir la página de actualizaciones: %s", error)
