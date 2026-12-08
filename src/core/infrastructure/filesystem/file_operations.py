import logging
import os
import shutil
import tempfile
import time

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

TRANSIENT_WINDOWS_ERRORS = frozenset({32, 33})


@dataclass(frozen=True, slots=True)
class FileRetryPolicy:

    max_retries: int = 5
    initial_delay: float = 0.25
    max_delay: float = 2.0
    multiplier: float = 2.0

    def __post_init__(self) -> None:

        if type(self.max_retries) is not int:
            raise TypeError("max_retries debe ser un entero")

        if self.max_retries < 0:
            raise ValueError("max_retries no puede ser negativo")

        if not 0 < self.initial_delay <= self.max_delay:
            raise ValueError("Intervalos de espera inválidos")

        if not 1 <= self.multiplier < float("inf"):
            raise ValueError("Multiplicador inválido")

        if self.max_delay == float("inf"):
            raise ValueError("max_delay debe ser finito")


class FileOperations:

    def __init__(
        self,
        policy: FileRetryPolicy | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:

        self._policy = policy or FileRetryPolicy()
        self._sleep = sleeper

    @staticmethod
    def is_transient_error(error: OSError) -> bool:

        return getattr(error, "winerror", None) in TRANSIENT_WINDOWS_ERRORS

    def _execute(
        self,
        operation: Callable[[], T],
        description: str,
    ) -> T:

        delay = self._policy.initial_delay

        for attempt in range(self._policy.max_retries + 1):

            try:
                return operation()

            except OSError as error:

                if not self.is_transient_error(error):
                    raise

                if attempt >= self._policy.max_retries:

                    logger.error(
                        "Reintentos agotados: %s. Error: %s",
                        description,
                        error,
                    )

                    raise

                logger.warning(
                    "Bloqueo transitorio: %s. "
                    "WinError=%s. Reintento %d/%d "
                    "en %.2f segundos",
                    description,
                    getattr(error, "winerror", None),
                    attempt + 1,
                    self._policy.max_retries,
                    delay,
                )

                self._sleep(delay)

                delay = min(
                    delay * self._policy.multiplier,
                    self._policy.max_delay,
                )

        raise RuntimeError("Estado inesperado de la política de reintentos")

    def replace(
        self,
        source: str | Path,
        destination: str | Path,
    ) -> None:

        source = Path(source)
        destination = Path(destination)

        self._execute(
            lambda: os.replace(source, destination),
            f"Reemplazar {source} -> {destination}",
        )

    def unlink(
        self,
        path: str | Path,
        *,
        missing_ok: bool = False,
    ) -> None:

        path = Path(path)

        self._execute(
            lambda: path.unlink(missing_ok=missing_ok),
            f"Eliminar {path}",
        )


    def publish(self, source: str | Path, destination: str | Path) -> None:
        """Publica un archivo completo sin sobrescribir otro ni perder el origen."""
        source = Path(source)
        destination = Path(destination)

        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"El archivo de destino ya existe: {destination}")

        # El workspace y el destino pueden estar en volúmenes diferentes.
        descriptor, name = tempfile.mkstemp(
            prefix=".download_", suffix=".part", dir=destination.parent
        )
        stage = Path(name)
        try:
            os.close(descriptor)
            self._execute(
                lambda: shutil.copy2(source, stage),
                f"Copiar {source} -> {stage}",
            )
            if stage.stat().st_size != source.stat().st_size:
                raise OSError(f"Copia incompleta: {stage}")

            # En Windows rename no reemplaza destinos existentes.
            # En POSIX link ofrece la misma garantía de no sobrescritura.
            operation = os.rename if os.name == "nt" else os.link
            self._execute(
                lambda: operation(stage, destination),
                f"Publicar {stage} -> {destination}",
            )
        finally:
            try:
                self.unlink(stage, missing_ok=True)
            except OSError:
                # Nunca enmascarar el resultado de publicación.
                logger.warning("No se pudo limpiar el archivo %s", stage, exc_info=True)
