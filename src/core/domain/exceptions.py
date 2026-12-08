class DomainError(Exception):
    """Excepción base para errores del dominio."""


class InvalidStateTransition(DomainError):
    """Indica una transición de estado no permitida."""
