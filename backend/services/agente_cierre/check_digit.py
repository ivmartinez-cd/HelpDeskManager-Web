"""Digito verificador estilo EAN-13 usado como sufijo -N en las URLs de WebAgentes.

Verificado empiricamente contra 8 incidentes reales (ver INVESTIGACION.md del
proyecto "Agente de cierre" original):
839227->1, 839108->7, 839038->9, 837821->7, 829630->2, 810259->9, 810004->1, 595760->6.
"""


def check_digit(nro) -> int:
    digits = [int(d) for d in str(nro)]
    odd = sum(digits[0::2])
    even = sum(digits[1::2])
    total = odd * 3 + even
    return (10 - (total % 10)) % 10


def visit_id(nro) -> str:
    return f"{nro}-{check_digit(nro)}"
