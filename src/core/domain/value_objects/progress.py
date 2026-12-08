from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Progress:
    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("El progreso debe ser un número entero")

        if not 0 <= self.value <= 100:
            raise ValueError("El progreso debe estar entre 0 y 100")
