"""Motor de reglas para el cierre automatico de incidentes -- ver
AUTOCIERRE_REGLAS.md (raiz del repo) para la tabla completa acordada con Ivan.

Por ahora este modulo solo EVALUA elegibilidad (funcion pura, sin efectos
secundarios) -- no ejecuta ningun cierre ni carga de repuesto real todavia.
Arranca en modo dry-run: el resultado se persiste y se muestra en el panel
para que Ivan lo valide contra incidentes reales antes de habilitar la
ejecucion automatica.

Reglas (resumen, ver AUTOCIERRE_REGLAS.md para el detalle y el porque):
- Fecha: bloquea salvo que sea REVISAR por lectura insegura (fecha_legible
  False) cuyo valor, aun asi, coincide con la fecha del sistema, o por una
  posible confusion de trazo 1<->7 (frecuente en fechas manuscritas -- ver
  incidente 839368, "07/07" leido como "07/01") que al corregirla coincide.
- Repuesto: PENDIENTE_CARGA no bloquea (se auto-cargaria antes de cerrar,
  todavia no implementado); REVISAR sin codigo detectado si bloquea.
- Contador y Serie: cero tolerancia, cualquier REVISAR bloquea siempre.
- Red: nunca bloquea (hoja de red ausente es frecuentemente legitimo -- USB,
  o el tecnico se olvido de adjuntarla).
"""

from .confusiones import variantes_intercambio
from .fecha_utils import parse_fecha_es as _parse_fecha_es

# Motivo -> texto para mostrar en el panel / dejar como nota de auditoria.
EXCEPCIONES_LABELS = {
    "fecha_insegura_coincide": "Fecha manuscrita insegura, pero coincide con la fecha del sistema",
    "fecha_confusion_1_7": "Fecha no coincide, pero coincide si se corrige una posible confusion de trazo 1/7",
    "repuesto_pendiente_autocarga": "Repuesto detectado por codigo de barras, pendiente de auto-cargar",
    "red_ausente": "No se encontro hoja de datos de red (no se considera bloqueante)",
}

BLOQUEOS_LABELS = {
    "fecha": "Fecha no coincide o no es confiable",
    "repuesto": "Repuesto mencionado en las tareas sin codigo de barras detectado",
    "contador": "Contador de paginas no coincide con la hoja de configuracion impresa",
    "serie": "Numero de serie no coincide con la hoja de configuracion impresa",
}

def _fecha_coincide_con_tolerancia(finalizado: dict, planilla_fecha: dict) -> tuple[bool, bool]:
    """Compara la fecha leida contra la del sistema, probando tambien
    variantes con 1<->7 intercambiados -- 1 y 7 se prestan a confusion de
    trazo en fechas manuscritas, y en el mes cambian la fecha varios meses
    (ver incidente 839368: "07/07/2026" leido como "07/01/2026"). Devuelve
    (coincide, necesito_intercambio).

    necesito_intercambio=False y coincide=True solo puede pasar cuando la
    lectura es insegura (fecha_legible=False) -- si fuera legible y coincidiera
    de forma directa, check_fecha ya habria dado OK y nunca llegariamos aca.
    """
    fecha_sistema_iso = _parse_fecha_es(finalizado["Fecha"].split(" ")[0])
    raw = str(planilla_fecha.get("fecha_servicio", "")).strip()
    if not raw or fecha_sistema_iso is None:
        return False, False
    for variante in variantes_intercambio(raw, "17"):
        iso = _parse_fecha_es(variante)
        if iso is not None and iso == fecha_sistema_iso:
            return True, variante != raw
    return False, False


def evaluar_autocierre(
    finalizado: dict,
    planilla_fecha: dict,
    check_fecha_resultado: dict,
    check_repuesto_resultado: dict,
    check_contador_resultado: dict,
    check_serie_resultado: dict,
    check_red_resultado: dict,
) -> dict:
    """Evalua si un incidente ya auditado seria candidato a cierre automatico.

    planilla_fecha: los datos de planilla usados para calcular
    check_fecha_resultado (la version reverificada si hubo una segunda
    lectura de fecha, o la original si no).

    Devuelve {"elegible": bool, "checks_bloqueantes": [...], "excepciones_aplicadas": [...]}.
    Los codigos de checks_bloqueantes/excepciones_aplicadas son claves de
    BLOQUEOS_LABELS/EXCEPCIONES_LABELS para mostrar en la UI.
    """
    bloqueos: list[str] = []
    excepciones: list[str] = []

    if check_fecha_resultado["status"] == "REVISAR":
        coincide, necesito_intercambio = _fecha_coincide_con_tolerancia(finalizado, planilla_fecha)
        if coincide and necesito_intercambio:
            excepciones.append("fecha_confusion_1_7")
        elif coincide:
            excepciones.append("fecha_insegura_coincide")
        else:
            bloqueos.append("fecha")

    if check_repuesto_resultado["status"] == "REVISAR":
        bloqueos.append("repuesto")
    elif check_repuesto_resultado["status"] == "PENDIENTE_CARGA":
        excepciones.append("repuesto_pendiente_autocarga")

    if check_contador_resultado["status"] == "REVISAR":
        bloqueos.append("contador")

    if check_serie_resultado["status"] == "REVISAR":
        bloqueos.append("serie")

    if check_red_resultado["status"] == "REVISAR":
        excepciones.append("red_ausente")

    return {
        "elegible": not bloqueos,
        "checks_bloqueantes": bloqueos,
        "excepciones_aplicadas": excepciones,
    }
