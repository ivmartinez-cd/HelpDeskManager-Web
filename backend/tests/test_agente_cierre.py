from services.agente_cierre.audit import (
    _filtrar_adjuntos_por_fecha,
    auditar_incidente,
    check_contador,
    check_fecha,
    check_red,
    check_repuesto,
    check_serie,
)
from services.agente_cierre.autocierre import evaluar_autocierre
from services.agente_cierre.check_digit import check_digit, visit_id

_OK = {"status": "OK", "detalle": ""}
_NA = {"status": "N/A", "detalle": ""}
_REVISAR = {"status": "REVISAR", "detalle": ""}


def test_check_digit_casos_conocidos():
    # Verificados contra incidentes reales (ver INVESTIGACION.md del proyecto original).
    assert check_digit(839227) == 1
    assert check_digit(839108) == 7
    assert check_digit(839038) == 9
    assert check_digit(595760) == 6


def test_visit_id():
    assert visit_id(839227) == "839227-1"


def test_check_fecha_ok():
    instancia = {"Fecha": "05/07/2026 10:00"}
    planilla = {"fecha_servicio": "05/07/2026", "fecha_legible": True}
    assert check_fecha(instancia, planilla)["status"] == "OK"


def test_check_fecha_no_coincide():
    instancia = {"Fecha": "05/07/2026 10:00"}
    planilla = {"fecha_servicio": "06/07/2026", "fecha_legible": True}
    assert check_fecha(instancia, planilla)["status"] == "REVISAR"


def test_check_fecha_no_legible():
    instancia = {"Fecha": "05/07/2026 10:00"}
    planilla = {"fecha_servicio": "0?/07/2026", "fecha_legible": False}
    assert check_fecha(instancia, planilla)["status"] == "REVISAR"


def test_check_repuesto_no_aplica():
    resultado = check_repuesto("se realizo limpieza general", [], [])
    assert resultado["status"] == "N/A"


def test_check_repuesto_ya_registrado():
    resultado = check_repuesto("se reemplazo el fusor", [{"Articulo": "Fusor"}], [])
    assert resultado["status"] == "OK"


def test_check_repuesto_pendiente_carga():
    resultado = check_repuesto("se reemplazo el fusor", [], ["12345678"])
    assert resultado["status"] == "PENDIENTE_CARGA"
    assert resultado["codigos_pendientes"] == ["12345678"]


def test_check_repuesto_sin_codigo_detectado():
    resultado = check_repuesto("se cambio el toner", [], [])
    assert resultado["status"] == "REVISAR"


def test_check_contador_ok():
    counters = [{"TipoToma": "Informe S. Tecnico", "FechaToma": "05/07/2026", "Contador": "001234"}]
    instancia = {"Fecha": "05/07/2026 10:00"}
    planilla = {"contador_hoja_configuracion": "1234"}
    assert check_contador(counters, instancia, planilla)["status"] == "OK"


def test_check_contador_no_coincide():
    counters = [{"TipoToma": "Informe S. Tecnico", "FechaToma": "05/07/2026", "Contador": "001234"}]
    instancia = {"Fecha": "05/07/2026 10:00"}
    planilla = {"contador_hoja_configuracion": "9999"}
    assert check_contador(counters, instancia, planilla)["status"] == "REVISAR"


def test_check_contador_dentro_del_gap_coincide():
    # Caso real (incidente 838712): cierre 02/07/2026, el unico registro
    # "Informe S. Tecnico" en getCounters esta fechado 01/07/2026 (166768),
    # que es justo el valor de la hoja "Contador uso" que subio el tecnico.
    counters = [{"TipoToma": "Informe S. Tecnico", "FechaToma": "01/07/2026", "Contador": "166768"}]
    instancia = {"Fecha": "02/07/2026 09:36"}
    planilla = {"contador_hoja_configuracion": "166768"}
    resultado = check_contador(counters, instancia, planilla)
    assert resultado["status"] == "OK"
    assert "166768" in resultado["detalle"]


def test_check_contador_fuera_del_gap_revisa():
    counters = [{"TipoToma": "Informe S. Tecnico", "FechaToma": "20/06/2026", "Contador": "160000"}]
    instancia = {"Fecha": "02/07/2026 09:36"}
    planilla = {"contador_hoja_configuracion": "160000"}
    resultado = check_contador(counters, instancia, planilla)
    assert resultado["status"] == "REVISAR"


def test_check_contador_elige_el_informe_mas_cercano_dentro_del_gap():
    counters = [
        {"TipoToma": "Informe S. Tecnico", "FechaToma": "01/07/2026", "Contador": "166768"},
        {"TipoToma": "Informe S. Tecnico", "FechaToma": "26/02/2026", "Contador": "143008"},
    ]
    instancia = {"Fecha": "02/07/2026 09:36"}
    planilla = {"contador_hoja_configuracion": "166768"}
    resultado = check_contador(counters, instancia, planilla)
    assert resultado["status"] == "OK"


def test_check_serie_ok_normaliza_formato():
    planilla = {"serie_hoja_configuracion": "abc-123.456"}
    assert check_serie("ABC123456", planilla)["status"] == "OK"


def test_check_serie_sin_dato_sistema():
    assert check_serie("", {"serie_hoja_configuracion": "ABC123"})["status"] == "REVISAR"


def test_check_serie_rechaza_hostname_de_red():
    # Caso real (incidente 839311): la IA leyo el hostname del print server
    # Lexmark ("ET" + MAC) de la hoja Ethernet como si fuera el serie.
    resultado = check_serie("794Y5WY", {"serie_hoja_configuracion": "ET0021B73C5698"})
    assert resultado["status"] == "REVISAR"
    assert "nombre de host" in resultado["detalle"]


def test_check_serie_rechaza_mac():
    resultado = check_serie("794Y5WY", {"serie_hoja_configuracion": "00:21:B7:3C:56:98"})
    assert resultado["status"] == "REVISAR"
    assert "direccion MAC" in resultado["detalle"]


def test_check_serie_rechaza_ip():
    resultado = check_serie("794Y5WY", {"serie_hoja_configuracion": "192.168.1.50"})
    assert resultado["status"] == "REVISAR"
    assert "direccion IP" in resultado["detalle"]


def test_check_serie_no_confunde_serie_normal_con_sospechoso():
    # Un serie alfanumerico comun no debe caer en el filtro de red.
    assert check_serie("ABC123456", {"serie_hoja_configuracion": "ABC-123.456"})["status"] == "OK"


def test_check_serie_rechaza_hostname_samsung():
    # Caso real (incidentes 838502 y 836023, prueba local 2026-07-08): la IA
    # leyo el campo "Nombre de host"/"Host Name" de la hoja Samsung ("SEC" +
    # MAC) en vez del campo "Numero de serie del equipo" de al lado.
    resultado = check_serie("ZDBXBJFM6000GLA", {"serie_hoja_configuracion": "SEC8425199BFCBB"})
    assert resultado["status"] == "REVISAR"
    assert "nombre de host" in resultado["detalle"]


def test_check_serie_tolera_confusion_s_8():
    # Caso real (incidente 838712): sistema "ZDBXB8GH2F00CSK", la IA leyo
    # "ZDBXB8GH2F00C8K" de la hoja "Contador uso" -- unica diferencia es
    # S (sistema) vs 8 (lectura), confirmado como confusion de trazo por la
    # hoja "Network Configuration" del mismo incidente que sí coincidia.
    resultado = check_serie("ZDBXB8GH2F00CSK", {"serie_hoja_configuracion": "ZDBXB8GH2F00C8K"})
    assert resultado["status"] == "OK"
    assert "S/8" in resultado["detalle"]


def test_check_serie_no_tolera_diferencias_reales_aunque_haya_s_u_8():
    # La tolerancia S/8 no debe convertirse en un comodin: si ademas hay OTRA
    # diferencia de caracter que no es S/8, sigue siendo REVISAR.
    resultado = check_serie("ZDBXB8GH2F00CSK", {"serie_hoja_configuracion": "ZDBXB8GHZV00C8K"})
    assert resultado["status"] == "REVISAR"


def test_filtrar_adjuntos_por_fecha_descarta_visita_anterior():
    # Caso real (incidente 833693, prueba local 2026-07-08): el incidente tuvo
    # una visita el 15/05 (derivado a "espera de repuestos") y la que cerro el
    # 24/06 -- pdfs[0] por orden alfabetico tomaba la planilla vieja del 15/05.
    archivos = [
        "833693-8-2026-05-15-195356.pdf",
        "833693-8-2026-06-24-132826.pdf",
        "833693-8.pdf",
    ]
    resultado = _filtrar_adjuntos_por_fecha(archivos, "2026-06-24")
    assert resultado == ["833693-8-2026-06-24-132826.pdf"]


def test_filtrar_adjuntos_por_fecha_sin_fechas_no_cambia_nada():
    archivos = ["838576-3.pdf", "838576-3-extra.pdf"]
    assert _filtrar_adjuntos_por_fecha(archivos, "2026-07-07") == archivos


def test_filtrar_adjuntos_por_fecha_sin_objetivo_no_cambia_nada():
    archivos = ["833693-8-2026-05-15-195356.pdf", "833693-8-2026-06-24-132826.pdf"]
    assert _filtrar_adjuntos_por_fecha(archivos, None) == archivos


def test_filtrar_adjuntos_por_fecha_sin_ambiguedad_mantiene_archivo_sin_fecha():
    # Caso real (incidente 839368): unica visita (07/07), pero una de las
    # hojas ("Informe contador uso") se subio sin timestamp en el nombre.
    # No hay ambiguedad de visita (todos los datados comparten la misma
    # fecha) -- no debe descartarse el archivo sin fecha.
    archivos = [
        "839368-7-2026-07-07-200624.jpg",
        "839368-7-2026-07-07-201100.jpg",
        "839368-7.jpg",
    ]
    assert _filtrar_adjuntos_por_fecha(archivos, "2026-07-07") == archivos


def test_check_red_presente():
    assert check_red({"hoja_red_presente": True, "ip_red": "192.168.1.1"})["status"] == "OK"


def test_check_red_ausente():
    assert check_red({"hoja_red_presente": False})["status"] == "REVISAR"


# --- evaluar_autocierre (ver AUTOCIERRE_REGLAS.md) ---

_FINALIZADO = {"Fecha": "08/07/2026 10:00"}


def test_autocierre_todo_ok_es_elegible():
    resultado = evaluar_autocierre(_FINALIZADO, {"fecha_legible": True}, _OK, _NA, _OK, _OK, _OK)
    assert resultado == {"elegible": True, "checks_bloqueantes": [], "excepciones_aplicadas": []}


def test_autocierre_fecha_insegura_pero_coincide_no_bloquea():
    planilla_fecha = {"fecha_legible": False, "fecha_servicio": "08/07/2026"}
    resultado = evaluar_autocierre(_FINALIZADO, planilla_fecha, _REVISAR, _OK, _OK, _OK, _OK)
    assert resultado["elegible"] is True
    assert resultado["excepciones_aplicadas"] == ["fecha_insegura_coincide"]


def test_autocierre_fecha_insegura_y_no_coincide_bloquea():
    planilla_fecha = {"fecha_legible": False, "fecha_servicio": "09/07/2026"}
    resultado = evaluar_autocierre(_FINALIZADO, planilla_fecha, _REVISAR, _OK, _OK, _OK, _OK)
    assert resultado["elegible"] is False
    assert resultado["checks_bloqueantes"] == ["fecha"]


def test_autocierre_fecha_legible_pero_no_coincide_bloquea_sin_excepcion():
    # legible=True (lectura clara) y no coincide -- no aplica la excepcion de "insegura".
    planilla_fecha = {"fecha_legible": True, "fecha_servicio": "09/07/2026"}
    resultado = evaluar_autocierre(_FINALIZADO, planilla_fecha, _REVISAR, _OK, _OK, _OK, _OK)
    assert resultado["elegible"] is False
    assert resultado["checks_bloqueantes"] == ["fecha"]
    assert resultado["excepciones_aplicadas"] == []


def test_autocierre_fecha_confusion_1_7_en_mes_no_bloquea():
    # Caso real (incidente 839368): sistema 07/07/2026, la IA leyo con
    # confianza "07/01/2026" -- confusion de trazo 1/7 en el mes.
    planilla_fecha = {"fecha_legible": True, "fecha_servicio": "07/01/2026"}
    finalizado = {"Fecha": "07/07/2026 10:00"}
    resultado = evaluar_autocierre(finalizado, planilla_fecha, _REVISAR, _OK, _OK, _OK, _OK)
    assert resultado["elegible"] is True
    assert resultado["excepciones_aplicadas"] == ["fecha_confusion_1_7"]


def test_autocierre_fecha_confusion_1_7_en_dia_no_bloquea():
    planilla_fecha = {"fecha_legible": True, "fecha_servicio": "01/07/2026"}
    finalizado = {"Fecha": "07/07/2026 10:00"}
    resultado = evaluar_autocierre(finalizado, planilla_fecha, _REVISAR, _OK, _OK, _OK, _OK)
    assert resultado["elegible"] is True
    assert resultado["excepciones_aplicadas"] == ["fecha_confusion_1_7"]


def test_autocierre_fecha_sin_relacion_1_7_bloquea():
    # Ninguna variante de intercambio 1/7 resuelve la diferencia -- discrepancia real.
    planilla_fecha = {"fecha_legible": True, "fecha_servicio": "15/03/2026"}
    resultado = evaluar_autocierre(_FINALIZADO, planilla_fecha, _REVISAR, _OK, _OK, _OK, _OK)
    assert resultado["elegible"] is False
    assert resultado["checks_bloqueantes"] == ["fecha"]
    assert resultado["excepciones_aplicadas"] == []


def test_autocierre_repuesto_pendiente_carga_no_bloquea():
    pendiente = {"status": "PENDIENTE_CARGA", "detalle": "", "codigos_pendientes": ["123"]}
    resultado = evaluar_autocierre(_FINALIZADO, {"fecha_legible": True}, _OK, pendiente, _OK, _OK, _OK)
    assert resultado["elegible"] is True
    assert resultado["excepciones_aplicadas"] == ["repuesto_pendiente_autocarga"]


def test_autocierre_repuesto_revisar_bloquea():
    resultado = evaluar_autocierre(_FINALIZADO, {"fecha_legible": True}, _OK, _REVISAR, _OK, _OK, _OK)
    assert resultado["elegible"] is False
    assert resultado["checks_bloqueantes"] == ["repuesto"]


def test_autocierre_contador_revisar_bloquea_sin_excepcion():
    resultado = evaluar_autocierre(_FINALIZADO, {"fecha_legible": True}, _OK, _OK, _REVISAR, _OK, _OK)
    assert resultado["elegible"] is False
    assert resultado["checks_bloqueantes"] == ["contador"]


def test_autocierre_serie_revisar_bloquea_sin_excepcion():
    resultado = evaluar_autocierre(_FINALIZADO, {"fecha_legible": True}, _OK, _OK, _OK, _REVISAR, _OK)
    assert resultado["elegible"] is False
    assert resultado["checks_bloqueantes"] == ["serie"]


def test_autocierre_red_revisar_no_bloquea():
    resultado = evaluar_autocierre(_FINALIZADO, {"fecha_legible": True}, _OK, _OK, _OK, _OK, _REVISAR)
    assert resultado["elegible"] is True
    assert resultado["excepciones_aplicadas"] == ["red_ausente"]


def test_autocierre_multiples_bloqueos():
    resultado = evaluar_autocierre(_FINALIZADO, {"fecha_legible": True}, _OK, _OK, _REVISAR, _REVISAR, _OK)
    assert resultado["elegible"] is False
    assert resultado["checks_bloqueantes"] == ["contador", "serie"]


# --- auditar_incidente corta temprano sin adjuntos (no gasta SOAP extra ni IA) ---


class _FakeSoapSoloFinalizado:
    def get_incident_instances(self, nro):
        return [{"Estado": "Finalizado", "Fecha": "07/07/2026 10:00"}]

    def get_incident_jobs(self, nro):
        raise AssertionError("no deberia llamarse SOAP extra sin adjuntos")

    def get_incident_by_number(self, nro):
        raise AssertionError("no deberia llamarse SOAP extra sin adjuntos")

    def get_incident_details(self, nro):
        raise AssertionError("no deberia llamarse SOAP extra sin adjuntos")

    def get_incident_replacements(self, nro):
        raise AssertionError("no deberia llamarse SOAP extra sin adjuntos")

    def get_counters(self, maquina_id):
        raise AssertionError("no deberia llamarse SOAP extra sin adjuntos")


class _FakeWebSinAdjuntosValidos:
    def __init__(self, archivos):
        self._archivos = archivos

    def list_attachments(self, nro):
        return self._archivos

    def download_attachment(self, nombre):
        raise AssertionError("no deberia descargar nada sin adjuntos validos")


def _extract_fn_no_deberia_llamarse(*args, **kwargs):
    raise AssertionError("extract_fn no deberia llamarse sin adjuntos")


def test_auditar_incidente_sin_ningun_adjunto_corta_temprano():
    resultado = auditar_incidente(
        "839999", _FakeSoapSoloFinalizado(), _FakeWebSinAdjuntosValidos([]), _extract_fn_no_deberia_llamarse
    )
    assert resultado == {"incidente": "839999", "error": "Sin adjuntos cargados en WebAgentes -- no se puede auditar"}


def test_auditar_incidente_con_adjuntos_no_relevantes_corta_temprano():
    # Remito en excel, no es pdf/imagen -- no hay nada que la IA pueda leer.
    web = _FakeWebSinAdjuntosValidos(["839999-1-remito.xlsx", "839999-1.docx"])
    resultado = auditar_incidente("839999", _FakeSoapSoloFinalizado(), web, _extract_fn_no_deberia_llamarse)
    assert resultado == {"incidente": "839999", "error": "Sin adjuntos cargados en WebAgentes -- no se puede auditar"}
