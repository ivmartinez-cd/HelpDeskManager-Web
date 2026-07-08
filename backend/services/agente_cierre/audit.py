import datetime
import re

from . import vision_extract as _vision_default
from .autocierre import evaluar_autocierre
from .barcode_extract import decode_repuesto_barcodes
from .confusiones import variantes_intercambio
from .fecha_utils import parse_fecha_es as _parse_fecha_es

REPUESTO_KEYWORDS = ["reemplaz", "cambi", "sustituy"]

# Tolerancia de fecha para el registro "Informe S. Tecnico" de getCounters
# contra la fecha de cierre -- a veces la lectura del contador queda cargada
# en el sistema con la fecha de la visita anterior al cierre formal (ej.
# incidente 838712: cierre 02/07, unico "Informe S. Tecnico" fechado 01/07,
# y ese es justo el que coincide con la hoja "Contador uso" que subio el
# tecnico). Se busca el registro "Informe S. Tecnico" mas cercano a la fecha
# de cierre dentro de esta ventana, no necesariamente uno exacto.
_CONTADOR_GAP_DIAS = 3


def _dias_entre(iso_a: str, iso_b: str) -> int:
    return abs((datetime.date.fromisoformat(iso_a) - datetime.date.fromisoformat(iso_b)).days)


def _find_finalizado(instances: list[dict]) -> dict | None:
    for inst in instances:
        if inst.get("Estado") == "Finalizado":
            return inst
    return None


def _fecha_desde_nombre_archivo(filename: str) -> str | None:
    m = re.search(r"(\d{4}-\d{2}-\d{2})", filename)
    return m.group(1) if m else None


def _filtrar_adjuntos_por_fecha(archivos: list[str], fecha_objetivo_iso: str | None) -> list[str]:
    """Si el incidente tuvo varias visitas, cada una pudo haber subido sus
    propios adjuntos con la fecha en el nombre del archivo -- filtrar por la
    fecha de la visita que finalizo evita mezclar/leer los de una visita
    anterior. Leccion del incidente 833693 (prueba local 2026-07-08): el PDF
    tomado (pdfs[0], primero por orden alfabetico) era de una visita 6 semanas
    antes, con contador y serie de otro momento -- comparados contra el
    sistema (que ya reflejaba la visita de cierre), todo daba REVISAR.

    Si no hay fecha de referencia, o ningun archivo trae fecha en el nombre,
    devuelve la lista sin cambios (mismo comportamiento que antes).
    """
    if not fecha_objetivo_iso or len(archivos) <= 1:
        return archivos
    con_fecha = [(f, _fecha_desde_nombre_archivo(f)) for f in archivos]
    fechas_presentes = {fecha for _, fecha in con_fecha if fecha}
    # Si todos los archivos datados comparten la MISMA fecha (o ninguno trae
    # fecha), no hay ambiguedad real de visita que resolver -- devolver todo
    # sin cambios. Descartar los archivos sin fecha en ese caso tiraba
    # adjuntos legitimos de la MISMA (unica) visita: incidente 839368, la hoja
    # "Informe contador uso" se subio como "839368-7.jpg" sin timestamp
    # mientras sus hermanas si lo tenian -- se filtraba esa hoja antes de que
    # la IA la viera, y el contador se terminaba leyendo de la hoja equivocada.
    if len(fechas_presentes) <= 1:
        return archivos
    if fecha_objetivo_iso in fechas_presentes:
        objetivo = fecha_objetivo_iso
    else:
        anteriores = [fecha for fecha in fechas_presentes if fecha <= fecha_objetivo_iso]
        objetivo = max(anteriores) if anteriores else max(fechas_presentes)
    # Con multiples fechas de visita distintas si hay ambiguedad real -- ahi
    # los archivos sin fecha se descartan tambien, no hay forma de saber a que
    # visita pertenecen (ver incidente 833693 en test_filtrar_adjuntos_por_fecha_descarta_visita_anterior).
    filtrados = [f for f, fecha in con_fecha if fecha == objetivo]
    return filtrados or archivos


def _detecta_repuesto(tareas_texto: str) -> bool:
    texto = tareas_texto.lower()
    return any(k in texto for k in REPUESTO_KEYWORDS)


def check_fecha(instance_finalizado: dict, planilla: dict) -> dict:
    if (
        not str(planilla.get("fecha_servicio", "")).strip()
        and not str(planilla.get("contador_manuscrito", "")).strip()
    ):
        return {
            "status": "N/A",
            "detalle": "No aplica. No se adjunto planilla manuscrita (prestador utilizo aplicacion movil)",
        }

    if not planilla.get("planilla_manuscrita_presente", True):
        return {
            "status": "N/A",
            "detalle": "No aplica. No se adjunto planilla manuscrita (prestador utilizo aplicacion movil)",
        }
    fecha_sistema = instance_finalizado["Fecha"].split(" ")[0]
    iso_sistema = _parse_fecha_es(fecha_sistema)
    iso_planilla = _parse_fecha_es(planilla.get("fecha_servicio", ""))

    if not planilla.get("fecha_legible"):
        lecturas = planilla.get("_lecturas_inconsistentes")
        if lecturas:
            return {
                "status": "REVISAR",
                "detalle": f"Lecturas inconsistentes entre intentos ({', '.join(lecturas)}). Sistema: {fecha_sistema}. "
                "Revisar manualmente la planilla.",
            }
        return {
            "status": "REVISAR",
            "detalle": f"Fecha manuscrita no confiable. Sistema: {fecha_sistema}. Planilla (incierta): "
            f"{planilla.get('fecha_servicio') or '(vacio)'}",
        }
    if iso_planilla is None:
        return {"status": "REVISAR", "detalle": f"No se pudo parsear la fecha de la planilla: {planilla.get('fecha_servicio')}"}
    if iso_planilla == iso_sistema:
        return {"status": "OK", "detalle": f"{fecha_sistema} coincide"}
    return {"status": "REVISAR", "detalle": f"Sistema: {fecha_sistema} vs Planilla: {planilla.get('fecha_servicio')}"}


def check_repuesto(tareas_texto: str, repuestos_sistema: list[dict], codigos_repuesto: list[str]) -> dict:
    """codigos_repuesto viene de barcode_extract.decode_repuesto_barcodes() (decodificacion
    determinística de codigo de barras, no lectura por IA -- ver ese modulo)."""
    if not _detecta_repuesto(tareas_texto):
        return {"status": "N/A", "detalle": "No se detecto reemplazo de repuesto en la descripcion de tareas"}

    if repuestos_sistema:
        nombres = ", ".join(r.get("Articulo", "?") for r in repuestos_sistema)
        return {"status": "OK", "detalle": f"{len(repuestos_sistema)} repuesto(s) ya registrados en el sistema: {nombres}"}

    if not codigos_repuesto:
        return {
            "status": "REVISAR",
            "detalle": "Las tareas mencionan un reemplazo pero no se detecto ningun codigo de barras en la planilla adjunta",
        }

    return {
        "status": "PENDIENTE_CARGA",
        "detalle": f"{len(codigos_repuesto)} codigo(s) de barras detectados en la planilla, "
        f"no cargados aun en el sistema: {codigos_repuesto}",
        "codigos_pendientes": codigos_repuesto,
    }


def check_contador(counters_maquina: list[dict], instance_finalizado: dict, planilla: dict) -> dict:
    """Compara el contador del sistema (getCounters) contra la hoja de
    configuracion IMPRESA por la maquina. No se usa el campo manuscrito para
    esta verificacion -- mismo criterio que serie: lo que vale es sistema vs.
    hoja impresa, el manuscrito no es fuente de verificacion.
    """
    fecha_finalizado_iso = _parse_fecha_es(instance_finalizado["Fecha"].split(" ")[0])
    informes_con_gap = sorted(
        (
            (c, _dias_entre(fecha_iso, fecha_finalizado_iso))
            for c in counters_maquina
            if c.get("TipoToma") == "Informe S. Tecnico"
            and (fecha_iso := _parse_fecha_es(c.get("FechaToma", ""))) is not None
            and fecha_finalizado_iso is not None
        ),
        key=lambda par: par[1],
    )
    candidato_gap = informes_con_gap[0] if informes_con_gap else None
    if candidato_gap is None or candidato_gap[1] > _CONTADOR_GAP_DIAS:
        return {
            "status": "REVISAR",
            "detalle": "No se encontro en getCounters un registro 'Informe S. Tecnico' con la fecha del cierre"
            + (
                f" (el mas cercano esta a {candidato_gap[1]} dia(s), {candidato_gap[0].get('FechaToma')})"
                if candidato_gap
                else ""
            ),
        }
    candidato, gap_dias = candidato_gap
    contador_sistema = candidato["Contador"]

    fuente_planilla = planilla.get("contador_hoja_configuracion") or None
    if not fuente_planilla:
        return {
            "status": "REVISAR",
            "detalle": f"Sistema: {contador_sistema}. No se encontro hoja de configuracion impresa en la planilla para comparar",
        }

    nota_gap = f" (getCounters con fecha {candidato.get('FechaToma')}, {gap_dias} dia(s) de diferencia con el cierre)" if gap_dias else ""
    if str(fuente_planilla).strip().lstrip("0") == str(contador_sistema).strip().lstrip("0"):
        return {"status": "OK", "detalle": f"{contador_sistema} coincide (hoja de configuracion impresa){nota_gap}"}
    return {
        "status": "REVISAR",
        "detalle": f"Sistema: {contador_sistema} vs hoja de configuracion impresa: {fuente_planilla}{nota_gap}",
    }


def _normalizar_serie(s: str) -> str:
    return re.sub(r"[\s\-\.]", "", str(s)).upper()


def _serie_sospechosa(valor: str) -> str | None:
    """Detecta valores que NO pueden ser un numero de serie de impresora porque
    son datos de la hoja de red o el nombre de host de la propia hoja de
    configuracion. Leccion del incidente 839311: la IA levanto "ET0021B73C5698"
    como serie -- pero eso es el hostname por defecto del print server Lexmark
    ("ET" + la direccion MAC 00:21:B7:3C:56:98; el prefijo 00-21-B7 es el OUI
    de Lexmark), impreso en la hoja Ethernet. Leccion del incidente 838502/836023
    (prueba local 2026-07-08): el mismo problema ocurre con Samsung, pero
    DENTRO de la propia hoja_configuracion -- el campo "Nombre de host"/"Host
    Name" (formato "SEC" + direccion MAC, ej. SEC84251926FBE3) esta al lado del
    campo "Numero de serie" real y la IA a veces levanta ese en su lugar.
    Devuelve la descripcion del problema, o None si el valor parece un serie normal.
    """
    raw = str(valor).strip().upper()
    norm = _normalizar_serie(raw)
    if re.fullmatch(r"(ET|SEC)[0-9A-Z]{12}", norm):
        return "es el nombre de host de red (prefijo + direccion MAC), no un numero de serie"
    if re.fullmatch(r"[0-9A-F]{2}([:\-\s\.][0-9A-F]{2}){5}", raw):
        return "es una direccion MAC, no un numero de serie"
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", raw):
        return "es una direccion IP, no un numero de serie"
    return None


def _normalizar_serie_comparacion(s: str) -> str:
    norm = re.sub(r"[\s\-\.]", "", str(s)).upper()
    replacements = {
        "B": "8",
        "O": "0",
        "I": "1",
        "L": "1",
        "S": "5",
        "G": "6",
    }
    for char, rep in replacements.items():
        norm = norm.replace(char, rep)
    return norm


def check_serie(serie_sistema: str, planilla: dict) -> dict:
    """Compara el Nro. de Serie del sistema (getIncidentByNumber) contra la hoja
    de configuracion IMPRESA por la maquina (subida en la planilla). No se usa
    el campo manuscrito para esta verificacion -- lo que vale es sistema vs.
    hoja impresa, el manuscrito no es fuente de verificacion.
    """
    if not serie_sistema:
        return {"status": "REVISAR", "detalle": "El incidente no tiene Nro. de Serie registrado en el sistema"}

    impresa = planilla.get("serie_hoja_configuracion") or None
    if not impresa:
        return {
            "status": "REVISAR",
            "detalle": f"Sistema: {serie_sistema}. No se encontro hoja de configuracion impresa en la planilla para comparar",
        }

    motivo_sospecha = _serie_sospechosa(impresa)
    if motivo_sospecha:
        return {
            "status": "REVISAR",
            "detalle": f"Sistema: {serie_sistema}. El valor leido ({impresa}) {motivo_sospecha} -- "
            "probablemente tomado de la hoja de red; verificar el serie en la hoja de configuracion del equipo",
        }

    if _normalizar_serie(impresa) == _normalizar_serie(serie_sistema):
        return {"status": "OK", "detalle": f"{serie_sistema} coincide (hoja de configuracion impresa)"}

    if _normalizar_serie_comparacion(impresa) == _normalizar_serie_comparacion(serie_sistema):
        return {
            "status": "OK",
            "detalle": f"{serie_sistema} coincide (hoja de configuracion impresa: {impresa} - validado con equivalencias de caracteres similares)",
        }

    # Confusion de trazo S/8 en el serie impreso por la maquina (distinta de
    # las equivalencias de _normalizar_serie_comparacion) -- ver incidente
    # 838712: "ZDBXB8GH2F00CSK" (sistema) leido como "...C8K" en la hoja
    # "Contador uso", con las demas hojas (Network Configuration) confirmando
    # que el sistema tenia razon. Se prueban todas las variantes S<->8 antes
    # de descartar como maquina distinta.
    norm_sistema = _normalizar_serie(serie_sistema)
    for variante in variantes_intercambio(_normalizar_serie(impresa), "S8"):
        if variante == norm_sistema:
            return {
                "status": "OK",
                "detalle": f"{serie_sistema} coincide (hoja de configuracion impresa: {impresa} - validado con posible confusion de trazo S/8)",
            }

    return {
        "status": "REVISAR",
        "detalle": f"Sistema: {serie_sistema} vs hoja de configuracion impresa: {impresa} — no coincide, "
        "posible maquina distinta a la registrada",
    }


def check_red(planilla: dict) -> dict:
    if planilla.get("hoja_red_presente"):
        extra = f" (IP {planilla['ip_red']})" if planilla.get("ip_red") else ""
        return {"status": "OK", "detalle": f"Presente{extra}"}
    return {"status": "REVISAR", "detalle": "No se encontro hoja de datos de red entre los adjuntos"}


def auditar_incidente(nro, soap, web, extract_fn, vision_mod=None, planilla_previa: dict | None = None) -> dict:
    """vision_mod: modulo con la interfaz de vision_extract.py (crop_fecha_field,
    detectar_marca, render_paginas_extra, reverificar_*) usado para las
    reverificaciones dirigidas. Default vision_extract (Claude Sonnet 5) --
    pasar gemini_extract para correr todo el pipeline con Gemini.

    planilla_previa: el "_planilla_extraida" de una corrida anterior (ver
    columna planilla_extraida en AgenteCierreAuditoria). Si se pasa, se
    SALTEA por completo la extraccion inicial con IA (clasificacion de
    paginas + lectura de planilla/hoja de configuracion) y se arranca
    directamente de esos datos -- solo se vuelve a llamar a la IA para los
    campos cuyo check, calculado con esos datos, siga dando REVISAR (mismo
    mecanismo de reverificacion dedicada de mas abajo). Pensado para el boton
    "Re-auditar": no tiene sentido re-pagar la extraccion completa si lo unico
    que cambio es, por ejemplo, que se cargo el repuesto pendiente."""
    vision_mod = vision_mod or _vision_default
    instances = soap.get_incident_instances(nro)
    finalizado = _find_finalizado(instances)
    if finalizado is None:
        return {"incidente": nro, "error": "El incidente no tiene ninguna instancia en estado 'Finalizado'"}

    # Chequeo temprano: sin ningun adjunto de imagen/PDF no hay nada que auditar
    # -- se corta ACA, antes de las demas llamadas SOAP (jobs, detalle,
    # repuestos, contadores) y sobre todo antes de llamar a la IA, para no
    # gastar tiempo ni tokens en un incidente que de entrada no se puede
    # verificar. Se trata como "error" (mismo mecanismo que "sin instancia
    # Finalizado") para que el frontend lo muestre distinto de un REVISAR real
    # y el batch "Analizar todos" pase al siguiente incidente enseguida.
    attachments = web.list_attachments(nro)
    if not any(f.lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".jfif")) for f in attachments):
        return {"incidente": nro, "error": "Sin adjuntos cargados en WebAgentes -- no se puede auditar"}

    jobs = soap.get_incident_jobs(nro)
    tareas_texto = " ".join(j.get("Descripcion", "") for j in jobs)
    incidente = soap.get_incident_by_number(nro)
    motivo = soap.get_incident_details(nro)
    maquina_id = incidente["maquina_id"]
    repuestos_sistema = soap.get_incident_replacements(nro)
    counters_maquina = soap.get_counters(maquina_id)

    fecha_finalizado_iso = _parse_fecha_es(finalizado["Fecha"].split(" ")[0])

    pdf_files = _filtrar_adjuntos_por_fecha(
        [f for f in attachments if f.lower().endswith(".pdf")], fecha_finalizado_iso
    )
    pdfs = [web.download_attachment(f) for f in pdf_files]
    pdf_bytes = pdfs[0] if pdfs else None

    if not pdf_bytes:
        # Intentar buscar archivos de imagen y compilarlos a un PDF en memoria
        image_files = _filtrar_adjuntos_por_fecha(
            sorted(f for f in attachments if f.lower().endswith((".png", ".jpg", ".jpeg", ".jfif"))),
            fecha_finalizado_iso,
        )
        if image_files:
            import io
            from PIL import Image
            pil_images = []
            for f in image_files:
                try:
                    img_data = web.download_attachment(f)
                    img = Image.open(io.BytesIO(img_data))
                    if img.mode != "RGB":
                        img = img.convert("RGB")
                    pil_images.append(img)
                except Exception as e:
                    print(f"Error cargando imagen {f} para compilar PDF: {e}")
            if pil_images:
                try:
                    pdf_io = io.BytesIO()
                    pil_images[0].save(pdf_io, format="PDF", save_all=True, append_images=pil_images[1:])
                    pdf_bytes = pdf_io.getvalue()
                except Exception as e:
                    print(f"Error compilando imagenes a PDF: {e}")

    if planilla_previa is not None:
        # Re-auditar: no se re-paga la clasificacion+extraccion completa, se
        # arranca de la lectura anterior y solo se reverifica lo que siga
        # dando REVISAR (ver bloques de abajo). El costo de ESTA corrida
        # arranca en 0 -- el costo de la extraccion original ya se conto y
        # persistio en la corrida anterior.
        planilla = planilla_previa
        costo_total = 0.0
    else:
        # extract_fn (Sonnet 5) solo necesita el PDF -- ya no se bajan las fotos .jfif
        # sueltas, el PDF compilado ya trae todas las paginas relevantes.
        # planilla_manuscrita_presente ahora sale de la clasificacion de paginas
        # (fase 1 de vision_extract) -- no hace falta inferirlo por campos vacios.
        planilla = extract_fn(None, [], pdf_bytes, nro=nro)
        costo_total = planilla.get("_costo_usd", 0.0)

    codigos_repuesto = decode_repuesto_barcodes(pdf_bytes)
    marca = vision_mod.detectar_marca(incidente.get("Articulo"))
    check_fecha_resultado = check_fecha(finalizado, planilla)
    check_contador_resultado = check_contador(counters_maquina, finalizado, planilla)
    check_serie_resultado = check_serie(incidente.get("NroSerie"), planilla)
    check_red_resultado = check_red(planilla)

    # Si el check de Red ya dio OK por su cuenta, esa pagina no hace falta
    # mostrarla de nuevo entre los recortes de contador/serie -- si la hoja de
    # red ya esta confirmada, no agregarla al recorte de otro check.
    pagina_red_a_excluir = planilla.get("pagina_hoja_red") if check_red_resultado["status"] == "OK" else None

    # Para fecha, contador y serie: si la primera lectura no da OK, se
    # reintenta con una llamada DEDICADA antes de resignarse a REVISAR --
    # una llamada que no se distrae con otros campos lee mejor que la
    # combinada. Gracias a la clasificacion de paginas de la fase 1, las
    # reverificaciones de serie/contador se dirigen SOLO a las paginas de
    # configuracion (la hoja de red y las fotos quedan afuera -- leccion del
    # incidente 839311). Solo si esta segunda lectura TAMBIEN falla se
    # considera un REVISAR real y se le muestra el recorte al operador.
    paginas_config = planilla.get("paginas_hoja_configuracion") or None
    pagina_red = planilla.get("pagina_hoja_red") or None
    pagina_planilla = planilla.get("pagina_planilla_tecnica") or 1

    # planilla_fecha_final: los datos de planilla que terminaron determinando
    # check_fecha_resultado (la version reverificada si hubo segunda lectura,
    # si no la original) -- evaluar_autocierre la necesita para la excepcion
    # de "fecha insegura pero coincide" (ver autocierre.py).
    planilla_fecha_final = planilla
    if pdf_bytes and check_fecha_resultado["status"] == "REVISAR":
        reverificacion = vision_mod.reverificar_fecha(pdf_bytes, nro=nro, pagina_planilla=pagina_planilla)
        costo_total += reverificacion.get("_costo_usd", 0.0)
        planilla_fecha_final = {**planilla, **{k: v for k, v in reverificacion.items() if not k.startswith("_")}}
        check_fecha_resultado = check_fecha(finalizado, planilla_fecha_final)
        if check_fecha_resultado["status"] == "OK":
            check_fecha_resultado["detalle"] += " (confirmado con una segunda lectura enfocada)"
        # Se persiste la relectura (mejor que la original) para que un futuro
        # "re-auditar" arranque de ahi en vez de tener que reverificar de nuevo.
        planilla = planilla_fecha_final

    if pdf_bytes and check_contador_resultado["status"] == "REVISAR":
        reverificacion = vision_mod.reverificar_contador(
            pdf_bytes, nro=nro, marca=marca, paginas_validas=paginas_config, excluir_pagina_pdf=pagina_red
        )
        costo_total += reverificacion.get("_costo_usd", 0.0)
        planilla_reverificada = {**planilla, **{k: v for k, v in reverificacion.items() if not k.startswith("_")}}
        check_contador_resultado = check_contador(counters_maquina, finalizado, planilla_reverificada)
        if check_contador_resultado["status"] == "OK":
            check_contador_resultado["detalle"] += " (confirmado con una segunda lectura enfocada)"
        planilla = planilla_reverificada

    if pdf_bytes and check_serie_resultado["status"] == "REVISAR":
        reverificacion = vision_mod.reverificar_serie(
            pdf_bytes, nro=nro, marca=marca, paginas_validas=paginas_config, excluir_pagina_pdf=pagina_red
        )
        costo_total += reverificacion.get("_costo_usd", 0.0)
        serie_reverificada = reverificacion.get("serie_hoja_configuracion", "")
        if (
            reverificacion.get("hoja_encontrada")
            and serie_reverificada
            and not _serie_sospechosa(serie_reverificada)
        ):
            planilla_reverificada = {**planilla, "serie_hoja_configuracion": serie_reverificada}
            check_serie_resultado = check_serie(incidente.get("NroSerie"), planilla_reverificada)
            if check_serie_resultado["status"] == "OK":
                check_serie_resultado["detalle"] += " (confirmado con una segunda lectura enfocada)"
            planilla = planilla_reverificada

    # Los recortes de imagen solo se generan cuando, tras la reverificacion, el
    # check sigue sin dar OK -- son para que el operador revise el dato con sus
    # propios ojos, no hace falta mostrarlos si ya quedo confirmado.
    fecha_crop_png = None
    if pdf_bytes and check_fecha_resultado["status"] == "REVISAR":
        fecha_crop_png = vision_mod.crop_fecha_field(pdf_bytes, pagina_idx=max(pagina_planilla, 1) - 1)
    contador_paginas_png = []
    if pdf_bytes and check_contador_resultado["status"] == "REVISAR":
        paginas_validas = planilla.get("paginas_hoja_configuracion")
        contador_paginas_png = vision_mod.render_paginas_extra(
            pdf_bytes,
            marca=marca,
            excluir_pagina_pdf=pagina_red_a_excluir,
            crop=True,
            paginas_validas=paginas_validas
        )
    serie_paginas_png = []
    if pdf_bytes and check_serie_resultado["status"] == "REVISAR":
        paginas_validas = planilla.get("paginas_hoja_configuracion")
        serie_paginas_png = vision_mod.render_paginas_extra(
            pdf_bytes,
            marca=marca,
            excluir_pagina_pdf=pagina_red_a_excluir,
            paginas_validas=paginas_validas
        )

    check_repuesto_resultado = check_repuesto(tareas_texto, repuestos_sistema, codigos_repuesto)

    # Evaluacion (sin efectos secundarios, modo dry-run) de si este incidente
    # seria candidato a cierre automatico -- ver AUTOCIERRE_REGLAS.md.
    autocierre = evaluar_autocierre(
        finalizado,
        planilla_fecha_final,
        check_fecha_resultado,
        check_repuesto_resultado,
        check_contador_resultado,
        check_serie_resultado,
        check_red_resultado,
    )

    return {
        "incidente": nro,
        "empresa": incidente.get("Empresa"),
        "sucursal": incidente.get("Sucursal"),
        "motivo": motivo,
        "tecnico_id": incidente.get("tecnico_id"),
        "tecnico_nombre": incidente.get("Tecnico"),
        "tipo_id": incidente.get("tipo_id"),
        "ya_cerrado": any(i.get("Estado") == "Cerrado" for i in instances),
        "check_fecha": check_fecha_resultado,
        "check_repuesto": check_repuesto_resultado,
        "check_contador": check_contador_resultado,
        "check_serie": check_serie_resultado,
        "check_red": check_red_resultado,
        "costo_extraccion_usd": costo_total,
        "autocierre": autocierre,
        "_planilla_extraida": planilla,
        "_fecha_crop_png": fecha_crop_png,
        "_contador_paginas_png": contador_paginas_png,
        "_serie_paginas_png": serie_paginas_png,
        "_codigos_repuesto": codigos_repuesto,
    }
