"""Consulta de versiones; las actualizaciones se instalan mediante Inno Setup."""

import logging
import webbrowser
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
from queue import Empty, Queue
import re
import shutil
import tempfile
import threading
from urllib.parse import urljoin, urlsplit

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


# El actualizador de escritorio usa este flujo; la consulta anterior se
# conserva para compatibilidad con los consumidores del módulo.
INSTALLER_NAME = "Downloader_FMS_Installer.exe"
CHECKSUM_NAME = "SHA256.txt"
DOWNLOAD_BASE = "https://github.com/DiegoMS0606/YT_Download/releases/download/"
ALLOWED_HOSTS = {"github.com", "release-assets.githubusercontent.com",
                 "objects.githubusercontent.com", "github-releases.githubusercontent.com"}
MAX_INSTALLER_SIZE = 250 * 1024 * 1024


@dataclass(frozen=True)
class UpdateRelease:
    version: str
    tag: str
    installer_size: int = 0
    checksum_size: int = 0
    digest: str = ""

    @property
    def installable(self):
        return bool(self.installer_size and self.checksum_size)


def _asset(data, name, tag, limit):
    matches = [asset for asset in data.get("assets", [])
               if isinstance(asset, dict) and asset.get("name") == name]
    if len(matches) != 1:
        raise ValueError("Falta un archivo único de actualización.")
    asset = matches[0]
    size = asset.get("size")
    if (asset.get("state") != "uploaded" or type(size) is not int
            or not 0 < size <= limit
            or asset.get("browser_download_url") != f"{DOWNLOAD_BASE}{tag}/{name}"):
        raise ValueError("Archivo de actualización no válido.")
    return asset


def fetch_installable_update():
    response = requests.get(RELEASES_API, timeout=5, allow_redirects=False)
    response.raise_for_status()
    if response.status_code != 200:
        raise ValueError("Respuesta inesperada de GitHub.")
    data = response.json()
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag = data["tag_name"]
    if not isinstance(tag, str) or not re.fullmatch(r"v?\d+\.\d+\.\d+", tag):
        return None
    latest = Version(tag.removeprefix("v"))
    if latest <= Version(VERSION):
        return None
    try:
        installer = _asset(data, INSTALLER_NAME, tag, MAX_INSTALLER_SIZE)
        checksum = _asset(data, CHECKSUM_NAME, tag, 4096)
        digest = installer.get("digest") or ""
        if digest and not re.fullmatch(r"sha256:[a-fA-F0-9]{64}", digest):
            raise ValueError("Digest de GitHub no válido.")
    except (ValueError, TypeError):
        # Un lanzamiento sin los archivos esperados permite actualizar manualmente.
        return UpdateRelease(str(latest), tag)
    return UpdateRelease(str(latest), tag, installer["size"], checksum["size"], digest)


def _validate_download_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS
            or parsed.username or parsed.password or parsed.port not in (None, 443)):
        raise ValueError("Redirección de descarga no autorizada.")


def _download_asset(release, name, size, target):
    url = f"{DOWNLOAD_BASE}{release.tag}/{name}"
    for _ in range(6):
        _validate_download_url(url)
        with requests.get(url, stream=True, timeout=(10, 30), allow_redirects=False) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                url = urljoin(url, response.headers["Location"])
                continue
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError("Respuesta inesperada al descargar.")
            digest = hashlib.sha256()
            received = 0
            with target.open("xb") as output:
                for chunk in response.iter_content(256 * 1024):
                    if not chunk:
                        continue
                    received += len(chunk)
                    if received > size:
                        raise ValueError("Tamaño de descarga incorrecto.")
                    digest.update(chunk)
                    output.write(chunk)
            if received != size:
                raise ValueError("Descarga incompleta.")
            return digest.hexdigest()
    raise ValueError("Demasiadas redirecciones.")


def download_verified_update(release):
    if not release.installable or not re.fullmatch(r"v?\d+\.\d+\.\d+", release.tag):
        raise ValueError("No hay instalador válido.")
    folder = Path(tempfile.mkdtemp(prefix="Downloader_FMS-update-"))
    try:
        checksum_file = folder / CHECKSUM_NAME
        installer = folder / INSTALLER_NAME
        _download_asset(release, CHECKSUM_NAME, release.checksum_size, checksum_file)
        checksum = checksum_file.read_text(encoding="utf-8-sig").strip()
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?Downloader_FMS_Installer\.exe", checksum)
        if not match:
            raise ValueError("Formato del SHA256.txt no reconocido.")
        expected = match.group(1).lower()
        if release.digest and release.digest.lower() != f"sha256:{expected}":
            raise ValueError("El SHA-256 no coincide con el publicado por GitHub.")
        actual = _download_asset(release, INSTALLER_NAME, release.installer_size, installer)
        if actual != expected:
            raise ValueError("El SHA-256 del instalador no coincide. No se ejecutará.")
        return installer
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


class UpdateController:
    """Consulta y descarga en un hilo; preguntas y cierre solo desde Tk."""
    def __init__(self, app):
        self.app = app
        self.parent = app.root
        self.events = Queue()
        self.running = False
        self.manual = False

    def start(self, manual=False):
        if self.running or self.app.is_busy():
            return
        self.running = True
        self.manual = manual
        self._worker("release", fetch_installable_update)

    def _worker(self, event, operation):
        def run():
            try:
                self.events.put((event, operation()))
            except Exception as error:
                logger.exception("Error de actualización")
                self.events.put(("error", str(error)))
        try:
            threading.Thread(target=run, daemon=False).start()
        except Exception as error:
            self.events.put(("error", str(error)))
        self.parent.after(100, self._poll)

    def _finish(self):
        self.running = False
        if self.app._update_active:
            self.app.set_update_busy(False)

    def _poll(self):
        try:
            event, value = self.events.get_nowait()
        except Empty:
            self.parent.after(100, self._poll)
            return

        if event == "release":
            if value is None:
                self._finish()
                if self.manual:
                    messagebox.showinfo("Actualizaciones", "Ya tienes la última versión estable.", parent=self.parent)
                return
            if self.app.is_busy():
                self.events.put((event, value))
                self.parent.after(500, self._poll)
                return
            if not value.installable:
                self._finish()
                if messagebox.askyesno("Actualización disponible",
                        f"Está disponible la versión {value.version}. ¿Abrir GitHub para descargarla?",
                        parent=self.parent):
                    try:
                        if not webbrowser.open(RELEASES_PAGE):
                            raise RuntimeError("No se pudo abrir el navegador.")
                    except Exception as error:
                        messagebox.showerror("Actualizaciones", str(error), parent=self.parent)
                return
            if not messagebox.askyesno("Actualización disponible",
                    f"Está disponible la versión {value.version}. ¿Descargar el instalador verificado?",
                    parent=self.parent):
                self._finish()
                return
            self.app.set_update_busy(True)
            self._worker("installer", lambda: download_verified_update(value))
        elif event == "installer":
            if not messagebox.askyesno("Instalador verificado",
                    "La descarga y la verificación SHA-256 terminaron. "
                    "¿Abrir el instalador y cerrar Downloader_FMS?",
                    parent=self.parent) or not self.app._confirm_discard_metadata():
                shutil.rmtree(value.parent, ignore_errors=True)
                self._finish()
                return
            try:
                # ShellExecute permite mostrar UAC si Inno Setup requiere elevación.
                # No se usa shell ni argumentos construidos desde la red.
                os.startfile(str(value))
            except Exception as error:
                shutil.rmtree(value.parent, ignore_errors=True)
                self._finish()
                messagebox.showerror("Actualización", f"No se pudo abrir el instalador: {error}", parent=self.parent)
            else:
                self.parent.destroy()  # Inno Setup ofrece abrir la versión nueva al terminar.
        else:
            was_downloading = self.app._update_active
            self._finish()
            if self.manual or was_downloading:
                messagebox.showerror("Actualizaciones", f"No se pudo completar la actualización.\\n{value}", parent=self.parent)
