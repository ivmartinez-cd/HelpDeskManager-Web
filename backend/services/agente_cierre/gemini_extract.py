"""Extraccion de la planilla de servicio tecnico con Gemini, como alternativa a
vision_extract.py (Claude Sonnet 5) cuando no hay credito Anthropic disponible.

Mismo pipeline de dos fases (clasificacion de paginas + extraccion dirigida),
mismos prompts/tool schemas y misma logica de recorte de imagenes -- se
reutilizan tal cual desde vision_extract.py, que es la fuente unica de verdad
de esos textos. Lo unico que cambia es el cliente/SDK y el forzado de tool
use, adaptado a la API de google-genai.

Interfaz identica a vision_extract.py (mismos nombres y firmas de funcion),
para poder pasarse como extract_fn/vision_mod a audit.auditar_incidente sin
tocar esa logica de negocio.
"""

import csv
import datetime
import time

from google import genai
from google.genai import errors, types

from . import config
from .vision_extract import (
    _CLASIFICACION_PROMPT,
    _CLASIFICACION_TOOL,
    _DATA_DIR,
    _LOG_COSTOS_PATH,
    _CONTADOR_REVERIF_PROMPT,
    _CONTADOR_REVERIF_TOOL,
    _FECHA_REVERIF_PROMPT,
    _FECHA_REVERIF_TOOL,
    _HOJA_CONFIG_PROMPT,
    _HOJA_CONFIG_TOOL,
    _PLANILLA_TECNICA_PROMPT,
    _PLANILLA_TECNICA_TOOL,
    _SERIE_PROMPT,
    _SERIE_TOOL,
    _VACIO,
    _paginas_por_tipo,
    _render_paginas_mitades,
    crop_fecha_field,
    detectar_marca,
    render_paginas_extra,
)

_MAX_REINTENTOS = 4
_ESPERA_BASE_SEG = 5
_CODIGOS_REINTENTABLES = {429, 500, 502, 503, 504, 529}

# gemini-2.5-pro no permite desactivar el thinking (minimo 128), y sin limite
# (dinamico) a veces se dispara a 1000+ tokens de pensamiento por llamada,
# sumando varios segundos de latencia por incidente. Medido localmente
# (incidente 838502, 3 corridas por valor): con budget=512 la clasificacion de
# paginas y la lectura de contador/serie dieron los mismos resultados que el
# modo dinamico (que llego a tardar 14s+ en algunas corridas), pero ~25-30%
# mas rapido. budget=128 sí degrado la lectura de digitos/caracteres -- no usar.
_THINKING_BUDGET = 512

_client = None


def _registrar_costo(nro, model: str, usage, costo: float) -> None:
    """Mismo CSV que vision_extract._registrar_costo (backend/data/costos_ia_agente_cierre.csv)
    para poder comparar costo Gemini vs. Sonnet lado a lado."""
    _DATA_DIR.mkdir(exist_ok=True)
    es_nuevo = not _LOG_COSTOS_PATH.exists()
    salida_tokens = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
    with open(_LOG_COSTOS_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if es_nuevo:
            writer.writerow(["timestamp", "incidente", "modelo", "tokens_entrada", "tokens_salida", "costo_usd"])
        writer.writerow([
            datetime.datetime.now().isoformat(timespec="seconds"),
            nro or "",
            model,
            usage.prompt_token_count or 0,
            salida_tokens,
            f"{costo:.6f}",
        ])


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def _costo_usd(usage) -> float:
    entrada = (usage.prompt_token_count or 0) * config.GEMINI_PRECIO_ENTRADA_POR_MTOK / 1_000_000
    # candidates_token_count es la salida "visible"; thoughts_token_count (si el
    # modelo penso) se factura tambien como salida -- se suman ambos.
    salida_tokens = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
    salida = salida_tokens * config.GEMINI_PRECIO_SALIDA_POR_MTOK / 1_000_000
    return entrada + salida


def _generar_con_reintentos(client: genai.Client, **kwargs):
    ultimo_error = None
    for intento in range(_MAX_REINTENTOS):
        try:
            return client.models.generate_content(**kwargs)
        except errors.APIError as exc:
            if exc.code not in _CODIGOS_REINTENTABLES:
                raise
            ultimo_error = exc
            time.sleep(_ESPERA_BASE_SEG * (intento + 1))
    raise ultimo_error


def _llamada_tool(model: str, nro, tool: dict, contenido: list, max_tokens: int) -> dict:
    """Equivalente de vision_extract._llamada_tool: llamada con function
    calling forzado a UNA sola tool, devuelve sus args + costo.

    gemini-2.5-pro gasta "thinking" del mismo presupuesto de max_output_tokens
    antes de emitir la llamada a la tool -- si el pensamiento se come todo el
    presupuesto, la respuesta corta en MAX_TOKENS sin tool call. Ante ese caso
    se reintenta UNA vez duplicando el presupuesto.
    """
    client = _get_client()
    declaracion = types.FunctionDeclaration(
        name=tool["name"],
        description=tool["description"],
        parameters_json_schema=tool["input_schema"],
    )
    tool_config = types.ToolConfig(
        function_calling_config=types.FunctionCallingConfig(
            mode="ANY", allowed_function_names=[tool["name"]]
        )
    )
    tools = [types.Tool(function_declarations=[declaracion])]

    presupuesto = max_tokens
    for intento in range(2):
        resp = _generar_con_reintentos(
            client,
            model=model,
            contents=contenido,
            config=types.GenerateContentConfig(
                max_output_tokens=presupuesto,
                tools=tools,
                tool_config=tool_config,
                thinking_config=types.ThinkingConfig(thinking_budget=_THINKING_BUDGET),
            ),
        )
        llamadas = resp.function_calls or []
        if llamadas:
            break
        finish_reason = resp.candidates[0].finish_reason if resp.candidates else None
        if finish_reason != types.FinishReason.MAX_TOKENS or intento == 1:
            raise RuntimeError(
                f"Gemini no devolvio una llamada a la tool '{tool['name']}' (nro={nro}, "
                f"finish_reason={finish_reason})"
            )
        presupuesto *= 2

    args = dict(llamadas[0].args or {})
    datos = {
        k: (v.strip().strip("\"'").strip() if isinstance(v, str) else v)
        for k, v in args.items()
    }
    costo = _costo_usd(resp.usage_metadata)
    _registrar_costo(nro, model, resp.usage_metadata, costo)
    return {**datos, "_costo_usd": costo}


def _parte_imagen(img: bytes) -> types.Part:
    return types.Part.from_bytes(data=img, mime_type="image/png")


def _contenido_imagenes(imagenes: list[bytes], prompt: str) -> list:
    return [_parte_imagen(img) for img in imagenes] + [prompt]


def clasificar_paginas(pdf_bytes: bytes, model: str | None = None, nro: str | None = None) -> dict:
    model = model or config.GEMINI_MODEL
    contenido = [
        types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
        _CLASIFICACION_PROMPT,
    ]
    return _llamada_tool(model, nro, _CLASIFICACION_TOOL, contenido, max_tokens=2048)


def extraer_planilla_tecnica(pdf_bytes: bytes, pagina: int, model: str | None = None, nro: str | None = None) -> dict:
    model = model or config.GEMINI_MODEL
    imagenes = _render_paginas_mitades(pdf_bytes, [pagina])
    if not imagenes:
        return {"_costo_usd": 0.0}
    contenido = _contenido_imagenes(imagenes, _PLANILLA_TECNICA_PROMPT)
    return _llamada_tool(model, nro, _PLANILLA_TECNICA_TOOL, contenido, max_tokens=2048)


def extraer_hoja_configuracion(pdf_bytes: bytes, paginas: list[int], model: str | None = None, nro: str | None = None) -> dict:
    model = model or config.GEMINI_MODEL
    imagenes = _render_paginas_mitades(pdf_bytes, paginas)
    if not imagenes:
        return {"_costo_usd": 0.0}
    contenido = _contenido_imagenes(imagenes, _HOJA_CONFIG_PROMPT)
    return _llamada_tool(model, nro, _HOJA_CONFIG_TOOL, contenido, max_tokens=2048)


def reverificar_serie(
    pdf_bytes: bytes,
    model: str | None = None,
    nro: str | None = None,
    marca: str | None = None,
    paginas_validas: list[int] | None = None,
    excluir_pagina_pdf: int | None = None,
) -> dict:
    model = model or config.GEMINI_MODEL
    if paginas_validas:
        paginas = _render_paginas_mitades(pdf_bytes, paginas_validas, excluir_pagina_pdf=excluir_pagina_pdf)
    else:
        paginas = render_paginas_extra(pdf_bytes, marca=marca, excluir_pagina_pdf=excluir_pagina_pdf)
    if not paginas:
        return {"serie_hoja_configuracion": "", "hoja_encontrada": False, "_costo_usd": 0.0}
    contenido = _contenido_imagenes(paginas, _SERIE_PROMPT)
    return _llamada_tool(model, nro, _SERIE_TOOL, contenido, max_tokens=2048)


def reverificar_fecha(pdf_bytes: bytes, model: str | None = None, nro: str | None = None, pagina_planilla: int = 1) -> dict:
    model = model or config.GEMINI_MODEL
    crop = crop_fecha_field(pdf_bytes, pagina_idx=max(pagina_planilla, 1) - 1)
    if not crop:
        return {"fecha_servicio": "", "fecha_legible": False, "_costo_usd": 0.0}
    contenido = _contenido_imagenes([crop], _FECHA_REVERIF_PROMPT)
    return _llamada_tool(model, nro, _FECHA_REVERIF_TOOL, contenido, max_tokens=1024)


def reverificar_contador(
    pdf_bytes: bytes,
    model: str | None = None,
    nro: str | None = None,
    marca: str | None = None,
    paginas_validas: list[int] | None = None,
    excluir_pagina_pdf: int | None = None,
) -> dict:
    model = model or config.GEMINI_MODEL
    if paginas_validas:
        imagenes = _render_paginas_mitades(pdf_bytes, paginas_validas, excluir_pagina_pdf=excluir_pagina_pdf)
    else:
        imagenes = render_paginas_extra(pdf_bytes, marca=marca, excluir_pagina_pdf=excluir_pagina_pdf, crop=True)
    if not imagenes:
        return {"contador_hoja_configuracion": "", "_costo_usd": 0.0}
    contenido = _contenido_imagenes(imagenes, _CONTADOR_REVERIF_PROMPT)
    return _llamada_tool(model, nro, _CONTADOR_REVERIF_TOOL, contenido, max_tokens=1024)


def extract_planilla_data(
    _unused_client,
    images: list[bytes],
    pdf_bytes: bytes | None,
    model: str | None = None,
    nro: str | None = None,
) -> dict:
    """Firma compatible con audit.auditar_incidente(..., extract_fn) -- ver
    vision_extract.extract_planilla_data, misma logica de dos fases."""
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
