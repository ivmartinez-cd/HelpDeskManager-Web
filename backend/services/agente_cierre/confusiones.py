"""Utilidad generica para tolerar confusiones de trazo entre dos caracteres
visualmente parecidos (ej. 1/7 en fechas manuscritas, S/8 en seriales
impresos por la maquina) al comparar dos lecturas -- se prueban todas las
variantes de intercambiar el par de caracteres antes de descartar como un
mismatch real. Usado por audit.py (check_serie) y autocierre.py (excepcion
de fecha)."""


def variantes_intercambio(s: str, pares: str) -> list[str]:
    """Genera todas las variantes de s probando cada combinacion de
    intercambiar los dos caracteres de `pares` (ej. "17", "S8") en las
    posiciones donde aparece alguno de ellos. Incluye el original (sin
    intercambios) como una de las variantes."""
    if len(pares) != 2:
        raise ValueError("pares debe tener exactamente 2 caracteres")
    a, b = pares
    posiciones = [i for i, c in enumerate(s) if c in pares]
    variantes = []
    for mascara in range(1 << len(posiciones)):
        chars = list(s)
        for bit, pos in enumerate(posiciones):
            if mascara & (1 << bit):
                chars[pos] = b if chars[pos] == a else a
        variantes.append("".join(chars))
    return variantes
