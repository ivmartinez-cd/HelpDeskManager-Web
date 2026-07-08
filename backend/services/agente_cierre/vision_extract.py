import base64
import csv
import datetime
import io
import time
from pathlib import Path

import anthropic
import fitz
from PIL import Image

from . import config

_MAX_REINTENTOS = 4  # Numero maximo de reintentos para llamadas API
_ESPERA_BASE_SEG = 5

# Registro persistente de costo real por llamada, para poder cruzar contra la
# consola de Anthropic sin depender de calculos aproximados hechos "de memoria".
# Vive en backend/data/ (mismo directorio que ers_token.json -- gitignored,
# persiste en el volumen montado del contenedor).
_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_DATA_DIR = _BACKEND_DIR / "data"
_LOG_COSTOS_PATH = _DATA_DIR / "costos_ia_agente_cierre.csv"


def _registrar_costo(nro, model: str, usage, costo: float) -> None:
    _DATA_DIR.mkdir(exist_ok=True)
    es_nuevo = not _LOG_COSTOS_PATH.exists()
    with open(_LOG_COSTOS_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if es_nuevo:
            writer.writerow(["timestamp", "incidente", "modelo", "tokens_entrada", "tokens_salida", "costo_usd"])
        writer.writerow([
            datetime.datetime.now().isoformat(timespec="seconds"),
            nro or "",
            model,
            usage.input_tokens,
            usage.output_tokens,
            f"{costo:.6f}",
        ])

# Recorte del campo "Fecha" (caja superior derecha de la pagina de la planilla).
# Ya NO se usa para la extraccion en si (la extraccion dirigida lee la pagina
# completa de la planilla). Se mantiene para la re-verificacion enfocada de
# fecha y para mostrarselo al operador en el panel como ayuda visual.
_FECHA_CROP_BOX_REL = (0.42, 0.0, 1.0, 0.14)  # (x0, y0, x1, y1) como fraccion del tamano de pagina
_FECHA_CROP_DPI = 300

# La API de vision reescala toda imagen a ~1568px de lado largo, asi que una
# pagina A4 entera queda con muy poca resolucion efectiva para letra chica
# (el serie/contador de "Info del dispositivo" en fotos inclinadas: en el
# incidente 839311, 794Y5WY se leia 794T5WY a pagina completa). Por eso cada
# pagina se manda partida en mitades superior/inferior solapadas a 300 dpi:
# cada mitad aprovecha el limite de ~1568px por su cuenta y duplica la
# resolucion efectiva. El solape evita cortar un campo justo en el medio.
_MITADES_DPI = 300
_MITADES_SOLAPE = 0.10


# ==========================================================================
# FASE 1 -- CLASIFICACION DE PAGINAS
#
# Antes de extraer ningun dato, una llamada dedicada clasifica CADA pagina
# del PDF (planilla tecnica manuscrita / hoja de configuracion / estadisticas
# del dispositivo / hoja de red / foto / otra). La extraccion de cada campo
# (fase 2) despues se dirige SOLO a las paginas del tipo que corresponde.
#
# Motivacion (incidente 839311): la lectura combinada sobre el PDF entero,
# y peor aun la re-verificacion con recortes de banda sin contexto, terminaron
# tomando el hostname de red del print server Lexmark ("ET" + MAC, ej.
# ET0021B73C5698, impreso en la hoja Ethernet) como si fuera el numero de
# serie del equipo. Con la clasificacion previa, la hoja de red queda
# explicitamente excluida de la busqueda de serie/contador.
# ==========================================================================

_TIPOS_PAGINA = [
    "planilla_tecnica",
    "informe_servicio_app",
    "hoja_configuracion",
    "estadisticas_dispositivo",
    "hoja_red",
    "foto",
    "otra",
]

_CLASIFICACION_TOOL = {
    "name": "clasificar_paginas",
    "description": "Clasifica cada pagina del PDF adjunto de un incidente de servicio tecnico de impresoras",
    "input_schema": {
        "type": "object",
        "properties": {
            "paginas": {
                "type": "array",
                "description": "Una entrada por CADA pagina del PDF, en orden, sin saltear ninguna",
                "items": {
                    "type": "object",
                    "properties": {
                        "pagina": {
                            "type": "integer",
                            "description": "Numero de pagina, contando la primera del PDF como 1",
                        },
                        "tipo": {
                            "type": "string",
                            "enum": _TIPOS_PAGINA,
                            "description": "Tipo de pagina segun las definiciones del prompt",
                        },
                        "titulo": {
                            "type": "string",
                            "description": "Titulo o encabezado visible de la pagina si tiene (ej. 'Informe de Servicio Tecnico', 'Ethernet 10/100', 'Estadisticas del dispositivo'). String vacio si no tiene.",
                        },
                    },
                    "required": ["pagina", "tipo", "titulo"],
                },
            },
            "ip_red": {
                "type": "string",
                "description": "Direccion IP impresa en la hoja de red, si hay una pagina tipo hoja_red. String vacio si no hay.",
            },
        },
        "required": ["paginas", "ip_red"],
    },
}

_CLASIFICACION_PROMPT = """Sos un asistente que clasifica las paginas de un PDF adjunto a un incidente de servicio
tecnico de impresoras/fotocopiadoras de Canal Directo. Tu UNICA tarea en este paso es decir QUE ES cada pagina
(todavia no extraer datos). Clasifica CADA pagina del PDF en uno de estos tipos:

- planilla_tecnica: el formulario oficial en PAPEL titulado "Informe de Servicio Tecnico" de Canal Directo,
  COMPLETADO A MANO por el tecnico, con secciones estructuradas tipo "Datos Cliente", "Datos Impresora",
  "Sintoma de la falla", "Trabajo Realizado" y firmas del tecnico y del cliente al pie. Los valores de los
  campos (fecha, contador, serie) estan escritos con letra manuscrita.
- informe_servicio_app: el informe de servicio GENERADO E IMPRESO por la aplicacion movil o el sistema --
  encabezado tipo "Nro. de Servicio: NNNNNN-N", "Tecnico a cargo", y los datos del cliente y de la impresora
  en letra de imprenta de computadora (a lo sumo con una firma manuscrita al pie). ⚠️ Si los valores de los
  campos estan tipografiados por computadora en vez de escritos a mano, es informe_servicio_app, NO
  planilla_tecnica.
- hoja_configuracion: reporte IMPRESO por la propia impresora con los datos generales del equipo -- por ejemplo
  un menu/pagina de configuracion, "Informe contador uso" (Samsung), o una pagina Lexmark con la seccion
  "Info del dispositivo" (donde figuran "Numero de serie" del equipo y "Computo de pag.").
- estadisticas_dispositivo: hoja impresa titulada "Estadisticas del dispositivo" (tipica de Lexmark), con
  secciones como "Computo de caras del papel" / "Caras cargadas".
- hoja_red: hoja impresa de configuracion de RED de la impresora -- titulo tipo "Ethernet 10/100" o similar,
  con Direccion IP, Mascara de red, Gateway, direcciones de hardware (MAC/UAA/LAA) y/o nombre de host.
  ⚠️ Aunque esta hoja muestre algo parecido a un numero de serie (ej. un nombre de host "ET" seguido de 12
  caracteres hexadecimales, como ET0021B73C5698), sigue siendo hoja_red -- NO la clasifiques como
  hoja_configuracion.
- foto: fotografia de la maquina fisica, de sus etiquetas, de su pantalla/panel, o de repuestos.
- otra: cualquier otra cosa (remitos, hojas en blanco, etc.).

Si hay una hoja_red, anota tambien la Direccion IP que figura en ella (campo ip_red). No inventes: si un dato
no se ve, usa string vacio.

Llama a la herramienta clasificar_paginas con una entrada por cada pagina.
"""


# ==========================================================================
# FASE 2a -- EXTRACCION DE LA PLANILLA TECNICA MANUSCRITA
# Recibe UNICAMENTE la pagina clasificada como planilla_tecnica.
# ==========================================================================

_PLANILLA_TECNICA_TOOL = {
    "name": "extraer_planilla_tecnica",
    "description": "Extrae los campos manuscritos de la planilla de Informe de Servicio Tecnico de Canal Directo",
    "input_schema": {
        "type": "object",
        "properties": {
            "fecha_servicio": {
                "type": "string",
                "description": "Fecha del campo 'Fecha' manuscrito, formato DD/MM/YYYY tal como esta escrita. String vacio si no esta o no se ve.",
            },
            "fecha_legible": {
                "type": "boolean",
                "description": "true solo si no hay NINGUNA duda sobre dia/mes/anio de la fecha manuscrita",
            },
            "contador_manuscrito": {
                "type": "string",
                "description": "Valor del campo 'Contador' escrito a mano en la planilla. String vacio si no es legible o no esta.",
            },
            "contador_manuscrito_legible": {
                "type": "boolean",
                "description": "true solo si el contador manuscrito no tiene ninguna ambiguedad de digitos",
            },
            "serie_manuscrita": {
                "type": "string",
                "description": "Valor del campo 'Nro. Serie' o 'N° Serie' escrito a mano (seccion Datos Impresora). String vacio si no es legible o no esta.",
            },
            "serie_manuscrita_legible": {
                "type": "boolean",
                "description": "true solo si el numero de serie manuscrito no tiene ninguna ambiguedad de caracteres",
            },
            "estado_incidente_planilla": {
                "type": "string",
                "description": "Opcion marcada en 'ESTADO DEL INCIDENTE' (ej. TERMINADO, DEMORADO, ESP. REPUESTO, BACKUP). String vacio si no se distingue.",
            },
        },
        "required": [
            "fecha_servicio",
            "fecha_legible",
            "contador_manuscrito",
            "contador_manuscrito_legible",
            "serie_manuscrita",
            "serie_manuscrita_legible",
            "estado_incidente_planilla",
        ],
    },
}

_PLANILLA_TECNICA_PROMPT = """Estas imagenes son la planilla en papel "Informe de Servicio Tecnico" de Canal Directo,
completada a mano por el tecnico (la pagina esta partida en mitad superior e inferior, con un poco de solape,
para que puedas leer mejor la letra). Extrae UNICAMENTE los campos manuscritos de este formulario:

- "Fecha" (formato DD/MM/YYYY): transcribila tal como esta escrita. Marca fecha_legible=false ante cualquier
  duda real de trazo (ej. un digito que podria ser 5 o 7).
- "Contador": el valor numerico escrito a mano. Marca el booleano de legibilidad en false ante cualquier duda.
- "Nro. Serie" (seccion Datos Impresora): transcribilo caracter por caracter. Marca el booleano de legibilidad
  en false ante cualquier duda.
- "ESTADO DEL INCIDENTE": la opcion que este marcada.

No inventes valores. Si un dato no esta o no es legible, usa string vacio y marca el booleano correspondiente
en false.

Llama a la herramienta extraer_planilla_tecnica con los datos.
"""


# ==========================================================================
# FASE 2b -- EXTRACCION DE LA HOJA DE CONFIGURACION IMPRESA
# Recibe UNICAMENTE las paginas clasificadas como hoja_configuracion o
# estadisticas_dispositivo (la hoja de red y las fotos quedan afuera).
# Se manda la pagina COMPLETA (sin recorte): los titulos de seccion son lo
# que desambigua serie del equipo vs. serie del cartucho vs. datos de red.
# ==========================================================================

_HOJA_CONFIG_TOOL = {
    "name": "extraer_hoja_configuracion",
    "description": "Extrae el numero de serie y el contador de paginas de las hojas de configuracion impresas por la impresora",
    "input_schema": {
        "type": "object",
        "properties": {
            "serie_hoja_configuracion": {
                "type": "string",
                "description": "Numero de serie del EQUIPO impreso por la maquina (campo tipo 'Numero de serie' en la seccion de datos del dispositivo), caracter por caracter. String vacio si no figura en estas paginas.",
            },
            "contador_hoja_configuracion": {
                "type": "string",
                "description": "Contador de impresiones totales impreso por la maquina (ver reglas por marca en el prompt). String vacio si no figura.",
            },
        },
        "required": ["serie_hoja_configuracion", "contador_hoja_configuracion"],
    },
}

_HOJA_CONFIG_PROMPT = """Estas imagenes son hojas de configuracion/estadisticas IMPRESAS por la propia impresora
(no formularios manuscritos). Cada pagina esta partida en mitad superior e inferior, con un poco de solape,
para que puedas leer mejor la letra chica. Extrae dos datos, leyendo cada valor tal cual esta impreso,
caracter por caracter:

1. NUMERO DE SERIE del equipo: suele estar en una seccion tipo "Info del dispositivo" o similar, en un campo
"Numero de serie" o "Numero de serie del equipo", cerca de otros datos tecnicos (modelo, contador, etc.).
⚠️ CUIDADO en equipos Lexmark: mas abajo en la misma hoja hay OTRA seccion ("Informacion del cartucho" o
similar) que TAMBIEN tiene un campo "Numero de serie" -- pero ese es el del CARTUCHO/TONER, un dato distinto.
NO uses ese valor.
⚠️ CUIDADO: un nombre de host de red con formato "ET" + 12 caracteres hexadecimales (ej. ET0021B73C5698), o
una direccion MAC/UAA/LAA, NO son el numero de serie -- si solo ves valores de ese estilo, deja el campo vacio.
⚠️ CUIDADO en equipos Samsung: la MISMA hoja ("Informe contador uso", "Supplies Information", "Mapa menu",
"Contador uso", etc.) tiene, justo al lado de "Numero de serie del equipo"/"Machine Serial Number", un campo
separado "Nombre de host"/"Host Name"/"Nombr host" con formato "SEC" + 12 caracteres hexadecimales derivados
de la direccion MAC (ej. SEC84251926FBE3) -- eso tampoco es el numero de serie, aunque este pegado al lado.
Usa especificamente el campo "Numero de serie"/"Numero de serie del equipo"/"Machine Serial Number".

2. CONTADOR de impresiones totales, segun la marca:
- Lexmark:
  1. Si hay una hoja titulada "Estadisticas del dispositivo", busca la seccion "Computo de caras del papel"
     (o "Computo de caras de papel") y extrae el valor numerico de "Caras cargadas".
  2. Si hay una hoja de configuracion o menu, busca la seccion "Info del dispositivo" y extrae el valor
     numerico de "Computo de pag." (o "Cómputo de pág.").
- Samsung: si hay una hoja titulada "Informe contador uso" (o "Informe de contadores"), usa la seccion
  "Uso total" -- especificamente la columna "Total" (la mas a la derecha, suma de Impr. + Copia + Impr. fax),
  fila "Total" (la fila superior de esa columna, NO la fila "Mono" ni "Duplex" de mas abajo).
  ⚠️ CUIDADO: NO uses el campo "Impresiones totales" de la hoja "Informe de consumibles"/"Informe de
  suministros" ("Supplies Information") -- esa hoja tiene, en su seccion "Informacion general", un campo con
  el mismo nombre pero que reporta un numero LIGERAMENTE DISTINTO (un contador de otro origen, no el que usa
  el sistema para facturar). Si existe una hoja "Informe contador uso" entre estas paginas, esa es la fuente
  correcta -- ignora el numero de la hoja de consumibles aunque tambien diga "Impresiones totales".
  Si NO hay hoja "Informe contador uso" entre estas paginas, recien ahi usa como alternativa otros campos como
  "Computo de pag.", "Total Impressions", "Impresiones totales", "Impres. Mono Simple / Duplex / Total".
- Otras marcas: busca campos como "Computo de pag.", "Impres. totales", "Total Impressions",
  "Impresiones totales" o similar.

No inventes: si un dato no figura en estas paginas, usa string vacio.

Llama a la herramienta extraer_hoja_configuracion con los datos.
"""


_client = None


def _crop_pagina(pdf_bytes: bytes, pagina_idx: int, box_rel: tuple, dpi: int) -> bytes | None:
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        if len(doc) <= pagina_idx:
            return None
        page = doc[pagina_idx]
        zoom = dpi / 72
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        w, h = img.size
        x0, y0, x1, y1 = box_rel
        recorte = img.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))
        buf = io.BytesIO()
        recorte.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def crop_fecha_field(pdf_bytes: bytes, pagina_idx: int = 0) -> bytes | None:
    """Recorta y amplia la caja de Fecha de la pagina de la planilla (por
    defecto la primera), devuelta como PNG.

    Devuelve None si el PDF no se puede abrir/rasterizar. Se usa tanto para la
    re-verificacion enfocada como para mostrarle al operador el recorte en el
    panel cuando el check de fecha no dio OK.
    """
    return _crop_pagina(pdf_bytes, pagina_idx, _FECHA_CROP_BOX_REL, _FECHA_CROP_DPI)


# La hoja de configuracion impresa por la maquina esta en distinta posicion
# segun la marca -- verificado midiendo pixeles reales:
# - Samsung ("Informe contador uso"): el numero de serie esta MUY arriba,
#   ~12% de la altura de pagina -- recorte angosto, no hace falta mas.
# - Lexmark ("Info del dispositivo"): la posicion NO es estable -- varia segun
#   cuanto contenido tenga la seccion "Ayuda" que la precede. Un recorte
#   angosto calibrado con un solo caso fallo en otro incidente: se salteo
#   "Info del dispositivo" (arriba de la banda) y cayo de lleno en
#   "Información del cartucho" -- que TAMBIEN tiene un campo "Número de serie"
#   (el del toner, no el de la impresora) -- por eso trajo un valor de
#   cartucho en vez del de la maquina. Por esto Lexmark usa la banda generica
#   amplia, no una angosta -- la posicion no es lo bastante confiable.
# - Marca desconocida (HP u otras que no probamos): banda generica amplia.
# ⚠️ Leccion del incidente 839311: estas bandas aplicadas a paginas que NO son
# la hoja de configuracion (ej. la hoja de red Ethernet) recortan el titulo de
# la pagina y dejan strings "tipo serie" sin contexto (el hostname ET+MAC del
# print server Lexmark). Por eso las bandas SOLO se usan como fallback cuando
# no hay clasificacion de paginas -- cuando la hay, se mandan las paginas de
# configuracion COMPLETAS y las demas se excluyen.
# La marca se detecta directo del campo "Articulo" del SOAP (ej. "MFP Mono
# Samsung SL-M4580FX") -- dato exacto, sin necesidad de OCR ni adivinar.
_SERIE_PAGINAS_DPI = 300
_SERIE_PAGINAS_BOX_POR_MARCA = {
    "samsung": (0.0, 0.0, 1.0, 0.20),
    "lexmark": (0.48, 0.65, 1.0, 1.0),
}
_SERIE_PAGINAS_BOX_GENERICA = (0.0, 0.0, 1.0, 0.6)


def detectar_marca(articulo: str | None) -> str:
    """Detecta la marca de la impresora a partir del campo 'Articulo' del SOAP
    (ej. "MFP Mono Samsung SL-M4580FX") -- no es OCR, es un dato exacto que ya
    viene del sistema. Devuelve la marca en minuscula, o "" si no se reconoce
    ninguna de las que ya medimos.
    """
    texto = (articulo or "").lower()
    for marca in _SERIE_PAGINAS_BOX_POR_MARCA:
        if marca in texto:
            return marca
    return ""


def render_paginas_extra(
    pdf_bytes: bytes,
    marca: str | None = None,
    excluir_pagina_pdf: int | None = None,
    crop: bool = True,
    paginas_validas: list[int] | None = None,
    dpi: int = _SERIE_PAGINAS_DPI,
) -> list[bytes]:
    """Renderiza paginas del PDF como PNG, cada una opcionalmente recortada.

    - paginas_validas (1-indexado): si se pasa, se renderizan SOLO esas
      paginas (tipicamente las clasificadas como hoja de configuracion).
      Si no se pasa, fallback tradicional: todas menos la primera.
    - excluir_pagina_pdf (1-indexado): esa pagina se salta -- se usa para
      dejar afuera la hoja de red.
    - crop: con True se aplica la banda vertical por marca (o la generica);
      con False se devuelve la pagina completa (preserva los titulos de
      seccion, que son los que desambiguan equipo vs. cartucho vs. red).
      Se ignora (se manda pagina completa) cuando ya hay paginas_validas --
      ver nota abajo.
    """
    # La banda por marca fue calibrada para escaneos planos, no para fotos de
    # celular donde la posicion/rotacion de la hoja en el cuadro cambia foto a
    # foto -- ver incidente 838715: el recorte caia sobre papel en blanco y
    # fondo de la mesa, mientras el dato ("Computo de caras del papel") estaba
    # centro-izquierda de la pagina. Cuando YA hay clasificacion de paginas
    # (paginas_validas), siempre se manda la pagina completa, sin importar el
    # valor de `crop` -- la banda es estrictamente un fallback para cuando NO
    # hay clasificacion (ver render_paginas_extra() llamado sin paginas_validas
    # dentro de reverificar_serie/reverificar_contador).
    if not crop or paginas_validas is not None:
        box_rel = (0.0, 0.0, 1.0, 1.0)
    else:
        box_rel = _SERIE_PAGINAS_BOX_POR_MARCA.get((marca or "").lower(), _SERIE_PAGINAS_BOX_GENERICA)
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        zoom = dpi / 72
        x0, y0, x1, y1 = box_rel
        paginas = []
        for i in range(len(doc)):
            # Si se especificaron las paginas validas de configuracion, filtrar por ellas
            if paginas_validas is not None:
                if (i + 1) not in paginas_validas:
                    continue
            else:
                # Fallback tradicional: saltear la primera pagina (planilla manuscrita)
                if i == 0:
                    continue

            if excluir_pagina_pdf and (i + 1) == excluir_pagina_pdf:
                continue
            pix = doc[i].get_pixmap(matrix=fitz.Matrix(zoom, zoom))
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            w, h = img.size
            recorte = img.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))
            buf = io.BytesIO()
            recorte.save(buf, format="PNG")
            paginas.append(buf.getvalue())
        return paginas
    except Exception:
        return []


def _render_paginas_mitades(
    pdf_bytes: bytes,
    paginas: list[int],
    excluir_pagina_pdf: int | None = None,
) -> list[bytes]:
    """Renderiza paginas (1-indexadas) partidas en mitad superior e inferior
    solapadas, a alto DPI -- ver comentario de _MITADES_DPI. Devuelve los PNG
    en orden (mitad de arriba y de abajo de cada pagina)."""
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        zoom = _MITADES_DPI / 72
        salida = []
        for nro_pagina in paginas:
            if nro_pagina < 1 or nro_pagina > len(doc):
                continue
            if excluir_pagina_pdf and nro_pagina == excluir_pagina_pdf:
                continue
            pix = doc[nro_pagina - 1].get_pixmap(matrix=fitz.Matrix(zoom, zoom))
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            w, h = img.size
            corte_abajo = int(h * (0.5 + _MITADES_SOLAPE / 2))
            corte_arriba = int(h * (0.5 - _MITADES_SOLAPE / 2))
            for mitad in (img.crop((0, 0, w, corte_abajo)), img.crop((0, corte_arriba, w, h))):
                buf = io.BytesIO()
                mitad.save(buf, format="PNG")
                salida.append(buf.getvalue())
        return salida
    except Exception:
        return []


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _client


def _costo_usd(usage) -> float:
    entrada = usage.input_tokens * config.SONNET_PRECIO_ENTRADA_POR_MTOK / 1_000_000
    salida = usage.output_tokens * config.SONNET_PRECIO_SALIDA_POR_MTOK / 1_000_000
    return entrada + salida


def _crear_mensaje_con_reintentos(client: anthropic.Anthropic, **kwargs):
    """Reintenta con backoff simple ante errores transitorios (5xx / rate limit / conexion)."""
    ultimo_error = None
    for intento in range(_MAX_REINTENTOS):
        try:
            return client.messages.create(**kwargs)
        except (anthropic.InternalServerError, anthropic.RateLimitError, anthropic.APIConnectionError) as exc:
            ultimo_error = exc
            time.sleep(_ESPERA_BASE_SEG * (intento + 1))
    if ultimo_error is None:
        raise RuntimeError("No se pudo completar la llamada tras varios intentos")
    raise ultimo_error


def _llamada_tool(model: str, nro, tool: dict, contenido: list, max_tokens: int) -> dict:
    """Llamada con tool_choice forzado + registro de costo. Devuelve el input
    de la tool con _costo_usd agregado."""
    client = _get_client()
    resp = _crear_mensaje_con_reintentos(
        client,
        model=model,
        max_tokens=max_tokens,
        tools=[tool],
        tool_choice={"type": "tool", "name": tool["name"]},
        messages=[{"role": "user", "content": contenido}],
    )
    bloque_tool = next(b for b in resp.content if b.type == "tool_use")
    # El modelo a veces devuelve strings con comillas literales (ej. '""' en
    # vez de string vacio) -- se limpian aca para todos los campos de texto.
    datos = {
        k: (v.strip().strip("\"'").strip() if isinstance(v, str) else v)
        for k, v in dict(bloque_tool.input).items()
    }
    costo = _costo_usd(resp.usage)
    _registrar_costo(nro, model, resp.usage, costo)
    return {**datos, "_costo_usd": costo}


def _contenido_imagenes(imagenes: list[bytes], prompt: str) -> list:
    contenido = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(img).decode("ascii")}}
        for img in imagenes
    ]
    contenido.append({"type": "text", "text": prompt})
    return contenido


def clasificar_paginas(pdf_bytes: bytes, model: str | None = None, nro: str | None = None) -> dict:
    """FASE 1: clasifica cada pagina del PDF (planilla tecnica / hoja de
    configuracion / estadisticas / hoja de red / foto / otra) en una llamada
    dedicada, ANTES de extraer ningun dato. La extraccion de cada campo se
    dirige despues solo a las paginas del tipo correcto."""
    model = model or config.ANTHROPIC_MODEL
    b64 = base64.b64encode(pdf_bytes).decode("ascii")
    contenido = [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}},
        {"type": "text", "text": _CLASIFICACION_PROMPT},
    ]
    return _llamada_tool(model, nro, _CLASIFICACION_TOOL, contenido, max_tokens=1024)


def extraer_planilla_tecnica(pdf_bytes: bytes, pagina: int, model: str | None = None, nro: str | None = None) -> dict:
    """FASE 2a: extrae los campos manuscritos, mandando UNICAMENTE la pagina
    clasificada como planilla tecnica (1-indexada), en mitades solapadas a
    alto DPI para leer bien la letra manuscrita."""
    model = model or config.ANTHROPIC_MODEL
    imagenes = _render_paginas_mitades(pdf_bytes, [pagina])
    if not imagenes:
        return {"_costo_usd": 0.0}
    contenido = _contenido_imagenes(imagenes, _PLANILLA_TECNICA_PROMPT)
    return _llamada_tool(model, nro, _PLANILLA_TECNICA_TOOL, contenido, max_tokens=512)


def extraer_hoja_configuracion(pdf_bytes: bytes, paginas: list[int], model: str | None = None, nro: str | None = None) -> dict:
    """FASE 2b: extrae serie y contador impresos, mandando UNICAMENTE las
    paginas clasificadas como hoja de configuracion / estadisticas del
    dispositivo (1-indexadas), en mitades solapadas a alto DPI -- los titulos
    de seccion (que desambiguan equipo vs. cartucho vs. red) quedan dentro de
    cada mitad, y la letra chica se lee con el doble de resolucion efectiva."""
    model = model or config.ANTHROPIC_MODEL
    imagenes = _render_paginas_mitades(pdf_bytes, paginas)
    if not imagenes:
        return {"_costo_usd": 0.0}
    contenido = _contenido_imagenes(imagenes, _HOJA_CONFIG_PROMPT)
    return _llamada_tool(model, nro, _HOJA_CONFIG_TOOL, contenido, max_tokens=512)


_SERIE_TOOL = {
    "name": "reportar_serie",
    "description": "Reporta el numero de serie encontrado en la hoja de configuracion de la impresora",
    "input_schema": {
        "type": "object",
        "properties": {
            "serie_hoja_configuracion": {
                "type": "string",
                "description": "Numero de serie IMPRESO (no manuscrito) tal como aparece, caracter por caracter. String vacio si no se encuentra.",
            },
            "hoja_encontrada": {
                "type": "boolean",
                "description": "true si se encontro una hoja de configuracion con un campo de numero de serie entre las paginas",
            },
        },
        "required": ["serie_hoja_configuracion", "hoja_encontrada"],
    },
}

_SERIE_PROMPT = """Tu UNICA tarea es encontrar el numero de serie de la IMPRESORA/fotocopiadora en estas
paginas (hoja de configuracion, informe de contador, o reporte similar generado por la propia maquina --
NO el formulario manuscrito). Suele estar en una seccion tipo "Info del dispositivo" o similar, en un campo
"Numero de serie" o "Numero de serie del equipo", cerca de otros datos tecnicos (modelo, contador de paginas, etc.).

⚠️ CUIDADO: en equipos Lexmark, mas abajo en la misma hoja hay OTRA seccion separada llamada
"Informacion del cartucho" (o similar) que TAMBIEN tiene un campo llamado "Numero de serie" -- pero ese es
el numero de serie del CARTUCHO/TONER, un dato completamente distinto. NO uses ese valor. El que necesitas
es especificamente el de la seccion de datos generales del EQUIPO/dispositivo, no el del cartucho.

⚠️ CUIDADO: si entre las imagenes aparece una hoja de configuracion de RED (titulo tipo "Ethernet 10/100",
con Direccion IP, mascara, gateway), IGNORALA por completo. El nombre de host tipo "ET" seguido de 12
caracteres hexadecimales (ej. ET0021B73C5698) y las direcciones de hardware MAC/UAA/LAA que figuran ahi
NO son el numero de serie de la impresora.

⚠️ CUIDADO en equipos Samsung: la MISMA hoja de configuracion/contador tiene, al lado del campo de serie,
otro campo separado "Nombre de host"/"Host Name"/"Nombr host" con formato "SEC" + 12 caracteres hexadecimales
derivados de la direccion MAC (ej. SEC84251926FBE3) -- tampoco es el numero de serie, aunque este pegado al
lado. Fijate bien cual de los dos campos decis: el de "Numero de serie"/"Numero de serie del equipo", nunca
el de "Nombre de host".

Lee el valor tal cual esta impreso, caracter por caracter, con mucho cuidado -- es un dato clave para
verificar que la maquina reportada es la correcta. Si no encontras la seccion de datos del equipo (solo
la del cartucho o la de red, por ejemplo), marca hoja_encontrada=false y serie_hoja_configuracion vacio --
no uses el del cartucho ni datos de red como si fueran el de la impresora. No inventes.
"""


def reverificar_serie(
    pdf_bytes: bytes,
    model: str | None = None,
    nro: str | None = None,
    marca: str | None = None,
    paginas_validas: list[int] | None = None,
    excluir_pagina_pdf: int | None = None,
) -> dict:
    """Segunda lectura, dedicada SOLO al numero de serie.

    Si se conocen las paginas de configuracion (paginas_validas, salidas de la
    clasificacion de fase 1), se mandan SOLO esas paginas y COMPLETAS (sin la
    banda por marca) -- el titulo de la pagina es lo que evita confundir el
    serie del equipo con el del cartucho o con datos de la hoja de red.
    Sin clasificacion se cae al fallback tradicional: todas las paginas menos
    la 1, recortadas con la banda por marca.

    Se llama cuando la primera lectura no coincidio con el sistema. Si esta
    segunda lectura tampoco coincide, recien ahi se considera un REVISAR real
    (ver audit.check_serie y auditar_incidente).
    """
    model = model or config.ANTHROPIC_MODEL

    if paginas_validas:
        paginas = _render_paginas_mitades(pdf_bytes, paginas_validas, excluir_pagina_pdf=excluir_pagina_pdf)
    else:
        paginas = render_paginas_extra(pdf_bytes, marca=marca, excluir_pagina_pdf=excluir_pagina_pdf)
    if not paginas:
        return {"serie_hoja_configuracion": "", "hoja_encontrada": False, "_costo_usd": 0.0}

    contenido = _contenido_imagenes(paginas, _SERIE_PROMPT)
    return _llamada_tool(model, nro, _SERIE_TOOL, contenido, max_tokens=512)


_FECHA_REVERIF_TOOL = {
    "name": "reportar_fecha",
    "description": "Reporta la fecha manuscrita leida de la planilla",
    "input_schema": {
        "type": "object",
        "properties": {
            "fecha_servicio": {
                "type": "string",
                "description": "Fecha del campo 'Fecha' manuscrito, formato DD/MM/YYYY tal como esta escrita. String vacio si no se ve nada.",
            },
            "fecha_legible": {
                "type": "boolean",
                "description": "true solo si no hay NINGUNA duda sobre dia/mes/anio de la fecha manuscrita",
            },
        },
        "required": ["fecha_servicio", "fecha_legible"],
    },
}

_FECHA_REVERIF_PROMPT = """Tu UNICA tarea es leer con mucho cuidado el campo "Fecha" (manuscrito, formato DD/MM/YYYY)
de esta imagen recortada y ampliada de una planilla de servicio tecnico.

Mira cada trazo con atencion. Marca fecha_legible=false SOLO si de verdad hay ambiguedad real de trazo (ej. un
digito que podria ser 5 o 7 sin ninguna pista adicional). Si el trazo es claro, marca legible=true aunque el
numero resultante sea raro o no coincida con lo que esperarias. No inventes -- si no se ve nada, fecha_servicio
vacio y fecha_legible=false.
"""


def reverificar_fecha(pdf_bytes: bytes, model: str | None = None, nro: str | None = None, pagina_planilla: int = 1) -> dict:
    """Segunda lectura, dedicada SOLO a la fecha, usando el recorte ampliado del
    campo sobre la pagina de la planilla (1-indexada, por defecto la primera).
    Si esta segunda lectura tampoco da confianza, recien ahi se considera un
    REVISAR real.
    """
    model = model or config.ANTHROPIC_MODEL

    crop = crop_fecha_field(pdf_bytes, pagina_idx=max(pagina_planilla, 1) - 1)
    if not crop:
        return {"fecha_servicio": "", "fecha_legible": False, "_costo_usd": 0.0}

    contenido = _contenido_imagenes([crop], _FECHA_REVERIF_PROMPT)
    return _llamada_tool(model, nro, _FECHA_REVERIF_TOOL, contenido, max_tokens=256)


_CONTADOR_REVERIF_TOOL = {
    "name": "reportar_contador",
    "description": "Reporta el contador de paginas de la impresora leido de la hoja de configuracion impresa",
    "input_schema": {
        "type": "object",
        "properties": {
            "contador_hoja_configuracion": {
                "type": "string",
                "description": "Valor del contador de impresiones totales en la hoja de configuracion impresa (como 'Computo de pag.', 'Impres. totales', 'Total Impressions', o en Lexmark buscar 'Caras cargadas' en 'Computo de caras del papel', o 'Computo de pag.' en 'Info del dispositivo'). String vacio si no esta.",
            },
        },
        "required": ["contador_hoja_configuracion"],
    },
}

_CONTADOR_REVERIF_PROMPT = """Tu UNICA tarea es encontrar el contador de impresiones totales en estas paginas de la hoja de configuracion impresa por la propia maquina (NO el formulario manuscrito).

Reglas de busqueda de contador segun marca:
- En equipos Lexmark:
  1. Si ves una hoja titulada "Estadisticas del dispositivo", busca la seccion "Computo de caras del papel" (o "Computo de caras de papel") y extrae el valor numerico de "Caras cargadas".
  2. Si ves una hoja de configuracion o menu (como la titulada "Lexmark ... (Pagina 2)" o similar), busca la seccion "Info del dispositivo" y extrae el valor numerico de "Computo de pag." (o "Cómputo de pág.").
- En equipos Samsung: si hay una hoja titulada "Informe contador uso" (o "Informe de contadores"), usa la
  seccion "Uso total", columna "Total" (la de mas a la derecha), fila "Total" (la fila superior de esa
  columna). ⚠️ NO uses el campo "Impresiones totales" de la hoja "Informe de consumibles"/"Informe de
  suministros" ("Supplies Information") -- tiene el mismo nombre de campo pero reporta un numero distinto,
  no el que usa el sistema. Si no hay hoja "Informe contador uso", usa como alternativa "Computo de pag.",
  "Total Impressions", "Impresiones totales" o similar.
- Otras marcas: busca campos como "Computo de pag.", "Impres. totales", "Total Impressions", "Impresiones
  totales" o similar.

⚠️ NO tomes valores de una hoja de configuracion de RED (titulo tipo "Ethernet 10/100") ni de fotografias de
la maquina -- solo de reportes impresos de configuracion/estadisticas.

Lee el valor tal cual esta impreso, con mucho cuidado. No inventes -- si no encontras esa hoja o ese campo entre
las imagenes, usa string vacio.
"""


def reverificar_contador(
    pdf_bytes: bytes,
    model: str | None = None,
    nro: str | None = None,
    marca: str | None = None,
    paginas_validas: list[int] | None = None,
    excluir_pagina_pdf: int | None = None,
) -> dict:
    """Segunda lectura, dedicada SOLO al contador de la hoja de configuracion
    impresa. Mismo criterio que reverificar_serie: con clasificacion se mandan
    solo las paginas de configuracion completas; sin ella, fallback a la banda
    por marca sobre todas las paginas menos la 1.
    """
    model = model or config.ANTHROPIC_MODEL

    if paginas_validas:
        imagenes = _render_paginas_mitades(pdf_bytes, paginas_validas, excluir_pagina_pdf=excluir_pagina_pdf)
    else:
        imagenes = render_paginas_extra(pdf_bytes, marca=marca, excluir_pagina_pdf=excluir_pagina_pdf, crop=True)

    if not imagenes:
        return {"contador_hoja_configuracion": "", "_costo_usd": 0.0}

    contenido = _contenido_imagenes(imagenes, _CONTADOR_REVERIF_PROMPT)
    return _llamada_tool(model, nro, _CONTADOR_REVERIF_TOOL, contenido, max_tokens=256)


_VACIO = {
    "fecha_servicio": "",
    "fecha_legible": False,
    "contador_manuscrito": "",
    "contador_manuscrito_legible": False,
    "contador_hoja_configuracion": "",
    "serie_manuscrita": "",
    "serie_manuscrita_legible": False,
    "serie_hoja_configuracion": "",
    "hoja_red_presente": False,
    "ip_red": "",
    "pagina_hoja_red": 0,
    "estado_incidente_planilla": "",
    "planilla_manuscrita_presente": False,
    "pagina_planilla_tecnica": 0,
    "paginas_hoja_configuracion": [],
}


def _paginas_por_tipo(clasificacion: list[dict]) -> dict[str, list[int]]:
    por_tipo: dict[str, list[int]] = {}
    for item in clasificacion:
        try:
            pagina = int(item.get("pagina", 0))
        except (TypeError, ValueError):
            continue
        if pagina < 1:
            continue
        por_tipo.setdefault(str(item.get("tipo", "otra")), []).append(pagina)
    return por_tipo


def extract_planilla_data(
    _unused_client,
    images: list[bytes],
    pdf_bytes: bytes | None,
    model: str | None = None,
    nro: str | None = None,
) -> dict:
    """Firma compatible con audit.auditar_incidente(..., extract_fn).

    Extraccion en dos fases con Claude Sonnet 5:
    1. clasificar_paginas: una llamada dedicada dice QUE ES cada pagina del
       PDF (planilla tecnica / hoja de configuracion / estadisticas / hoja de
       red / foto / otra).
    2. Extraccion dirigida: los campos manuscritos se leen SOLO de la pagina
       de la planilla tecnica; serie y contador impresos se leen SOLO de las
       paginas de configuracion/estadisticas (paginas completas, sin recorte).
       La hoja de red y las fotos quedan excluidas de esas busquedas -- la
       leccion del incidente 839311, donde el hostname ET+MAC de la hoja
       Ethernet se colo como "numero de serie".

    El primer parametro se ignora, se mantiene por compatibilidad con el resto
    del pipeline. Cada llamada real se registra en el CSV de costos.
    """
    if not pdf_bytes:
        return {**_VACIO, "_costo_usd": 0.0}

    clasif = clasificar_paginas(pdf_bytes, model=model, nro=nro)
    costo = clasif.get("_costo_usd", 0.0)
    paginas_info = clasif.get("paginas") or []
    por_tipo = _paginas_por_tipo(paginas_info)

    pagina_planilla = (por_tipo.get("planilla_tecnica") or [0])[0]
    paginas_config = sorted(por_tipo.get("hoja_configuracion", []) + por_tipo.get("estadisticas_dispositivo", []))
    pagina_red = (por_tipo.get("hoja_red") or [0])[0]

    datos = dict(_VACIO)
    datos["planilla_manuscrita_presente"] = bool(pagina_planilla)
    datos["pagina_planilla_tecnica"] = pagina_planilla
    datos["paginas_hoja_configuracion"] = paginas_config
    datos["hoja_red_presente"] = bool(pagina_red)
    datos["pagina_hoja_red"] = pagina_red
    datos["ip_red"] = str(clasif.get("ip_red", "")) if pagina_red else ""

    if pagina_planilla:
        manuscritos = extraer_planilla_tecnica(pdf_bytes, pagina_planilla, model=model, nro=nro)
        costo += manuscritos.pop("_costo_usd", 0.0)
        datos.update({k: v for k, v in manuscritos.items() if k in _VACIO})

    if paginas_config:
        impresos = extraer_hoja_configuracion(pdf_bytes, paginas_config, model=model, nro=nro)
        costo += impresos.pop("_costo_usd", 0.0)
        datos.update({k: v for k, v in impresos.items() if k in _VACIO})

    return {
        **datos,
        "_clasificacion_paginas": paginas_info,
        "_costo_usd": costo,
    }
