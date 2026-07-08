"""Decodifica los codigos de barras de la seccion REPUESTOS UTILIZADOS de la
planilla, SIN usar ningun modelo de IA.

Historia (ver INVESTIGACION.md del proyecto "Agente de cierre" original): al
principio se le pedia a un modelo de vision que "transcriba los digitos" del
codigo de barras a partir de la foto/PDF, igual que el resto de los campos.
Eso resulto poco confiable -- el mismo codigo se leyo distinto en corridas
distintas. Pero esos codigos NO son solo numeros impresos: son codigos de
barras Code128 de verdad, pensados justamente para lectura automatica sin
ambiguedad. Un decodificador de codigos de barras (zxing-cpp) los lee de
forma deterministica, gratis y sin llamadas a ningun API. Validado 100%
contra los 6 incidentes conocidos (incluyendo un caso con la etiqueta pegada
torcida, que necesito una correccion de rotacion).
"""

import fitz
from PIL import Image, ImageFilter
import zxingcpp

_BANDA_REPUESTOS_REL = (0.50, 0.85)  # (y0, y1) como fraccion de la altura de la pagina 1
_DPI = 600
_ANGULOS_FALLBACK = [-5, 5, -8, 8, -10, 10, -3, 3, -15, 15]
_BLUR_RADIO = 2  # etiquetas con ruido/grano (no solo torcidas) necesitan desenfoque para decodificar


def _codigos_en(imagen) -> set[str]:
    return {r.text for r in zxingcpp.read_barcodes(imagen)}


def decode_repuesto_barcodes(pdf_bytes: bytes | None) -> list[str]:
    """Decodifica TODOS los codigos de barras presentes en la banda de
    REPUESTOS UTILIZADOS, no solo el primero que aparezca.

    Antes, apenas se encontraba un codigo se devolvia de inmediato -- eso
    hacia que si una etiqueta se decodificaba facil (ej. la del insumo/toner,
    mas limpia) y la OTRA no (ej. con ruido o doblada), esa segunda quedaba
    sin detectar por completo (caso real: incidente 839223, 2 etiquetas, solo
    se traia la del toner). Ahora se prueban varias variantes (imagen tal
    cual, con desenfoque leve para limpiar ruido/grano, y con rotacion si
    hace falta) y se UNEN todos los codigos encontrados en cualquiera de
    ellas, en vez de quedarse con el primer resultado no vacio.
    """
    if not pdf_bytes:
        return []

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        page = doc[0]
        zoom = _DPI / 72
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
        w, h = img.size
        y0, y1 = _BANDA_REPUESTOS_REL
        recorte = img.crop((0, int(h * y0), w, int(h * y1)))
    except Exception:
        return []

    codigos = _codigos_en(recorte)
    codigos |= _codigos_en(recorte.filter(ImageFilter.GaussianBlur(_BLUR_RADIO)))

    for angulo in _ANGULOS_FALLBACK:
        rotado = recorte.rotate(angulo, expand=True, fillcolor=255)
        codigos |= _codigos_en(rotado)
        codigos |= _codigos_en(rotado.filter(ImageFilter.GaussianBlur(_BLUR_RADIO)))

    return sorted(codigos)
