"""
Tests de caracterizacion del algoritmo de proyeccion de contadores (Fase 3,
migracion del modulo Contadores a HelpDeskManager-Unificacion). Documentan el
comportamiento REAL y ACTUAL de proyeccion_contadores.py para las ramas que
test_proyeccion.py no cubre (reset, ventana reciente, umbral, antiguedad
maxima, tolerancia, SIN DATOS). No son tests de "deberia hacer" - son
snapshots de lo que la app vieja hace hoy, para validar la reescritura contra
ellos (no se puede romper esto sin que sea una decision explicita).
"""
import os
import pandas as pd
from datetime import date
from services.proyeccion_contadores import ejecutar_proyeccion


def _run(datos, fecha_toma, tmp_path, **kwargs):
    excel_path = tmp_path / "in.xlsx"
    pd.DataFrame(datos).to_excel(excel_path, header=False, index=False)
    output_dir = tmp_path / "out"
    output_dir.mkdir(exist_ok=True)
    _, _, _, kpi, records, _, audit = ejecutar_proyeccion(
        file_input=str(excel_path), fecha_toma=fecha_toma,
        folder_salida=str(output_dir), **kwargs,
    )
    return kpi, records, audit


HEADER = ["Reporte", "", "", "", "", "", ""]
COLS = ["Articulo", "Nro Serie", "Sector", "Fecha", "Tipo Contador", "Clase", "Contador"]


def test_reset_por_tipo_contador_reiniciar(tmp_path):
    # Reset explicito via "Tipo Contador" == "Reiniciar Contador": la tendencia
    # se calcula SOLO desde el reset en adelante, ignorando el historial previo.
    datos = [HEADER, COLS,
        ["X", "S1", "A", "01/01/2026", "Lectura", "Mono", 90000],
        ["X", "S1", "A", "10/01/2026", "Reiniciar Contador", "Mono", 0],
        ["X", "S1", "A", "20/01/2026", "Lectura", "Mono", 1000],
    ]
    kpi, records, _ = _run(datos, date(2026, 1, 30), tmp_path,
        tolerancia_dias=2, min_dias_intervalo=1, ventana_reciente_dias=365,
        umbral_minimo_consumo=0.2, max_antiguedad_lectura_dias=365)
    row = records[0]
    assert row["Metodo"] == "PROYECTADO"
    # consumo = (1000-0)/10 = 100/dia; dias_proy = 30-20 = 10 -> 0 + 100*10 = 1000
    assert row["Consumo Diario Promedio"] == 100.0
    assert row["Contador Proyectado"] == 2000


def test_reset_por_caida_de_contador_sin_flag(tmp_path):
    # Reset implicito: el contador BAJA entre dos lecturas consecutivas sin
    # que "Tipo Contador" diga "Reiniciar Contador". Se detecta igual.
    datos = [HEADER, COLS,
        ["X", "S2", "A", "01/01/2026", "Lectura", "Mono", 50000],
        ["X", "S2", "A", "10/01/2026", "Lectura", "Mono", 500],  # bajo -> reset implicito
        ["X", "S2", "A", "20/01/2026", "Lectura", "Mono", 1500],
    ]
    kpi, records, _ = _run(datos, date(2026, 1, 30), tmp_path,
        tolerancia_dias=2, min_dias_intervalo=1, ventana_reciente_dias=365,
        umbral_minimo_consumo=0.2, max_antiguedad_lectura_dias=365)
    row = records[0]
    # consumo = (1500-500)/10 = 100/dia (calculado sobre el tramo post-reset),
    # pero la proyeccion parte de la ULTIMA lectura conocida (1500@20/01,
    # no del punto de reset) -> 1500 + 100*10 dias hasta la toma = 2500.
    # (Verificado corriendo el algoritmo real: no es un supuesto.)
    assert row["Contador Proyectado"] == 2500
    assert row["Consumo Diario Promedio"] == 100.0


def test_umbral_minimo_consumo_fuerza_cero(tmp_path):
    # Consumo calculado (0.1/dia) esta POR DEBAJO del umbral (0.2) -> se
    # fuerza a 0.0 y el contador proyectado repite el ultimo valor conocido.
    datos = [HEADER, COLS,
        ["X", "S3", "A", "01/01/2026", "Lectura", "Mono", 1000],
        ["X", "S3", "A", "11/01/2026", "Lectura", "Mono", 1001],  # 0.1/dia
    ]
    kpi, records, _ = _run(datos, date(2026, 1, 21), tmp_path,
        tolerancia_dias=2, min_dias_intervalo=1, ventana_reciente_dias=365,
        umbral_minimo_consumo=0.2, max_antiguedad_lectura_dias=365)
    row = records[0]
    assert row["Consumo Diario Promedio"] == 0.0
    assert row["Contador Proyectado"] == 1001  # replica el ultimo, no suma nada


def test_max_antiguedad_lectura_fuerza_consumo_cero(tmp_path):
    # La ultima lectura historica es mas vieja que max_antiguedad_lectura_dias
    # -> la tendencia se fuerza a 0 aunque haya un consumo real calculable.
    datos = [HEADER, COLS,
        ["X", "S4", "A", "01/01/2025", "Lectura", "Mono", 1000],
        ["X", "S4", "A", "01/02/2025", "Lectura", "Mono", 4000],  # 100/dia
    ]
    kpi, records, _ = _run(datos, date(2026, 6, 1), tmp_path,
        tolerancia_dias=2, min_dias_intervalo=1, ventana_reciente_dias=3650,
        umbral_minimo_consumo=0.2, max_antiguedad_lectura_dias=365)
    row = records[0]
    assert row["Consumo Diario Promedio"] == 0.0
    assert row["Contador Proyectado"] == 4000  # replica el ultimo conocido


def test_tolerancia_usa_ultima_lectura_como_real_sin_proyectar(tmp_path):
    # Lectura a <= tolerancia_dias de la fecha de toma -> se usa tal cual
    # como si fuera REAL, sin aplicar ninguna proyeccion (Metodo == "REAL").
    datos = [HEADER, COLS,
        ["X", "S5", "A", "01/01/2026", "Lectura", "Mono", 1000],
        ["X", "S5", "A", "18/01/2026", "Lectura", "Mono", 5000],  # a 2 dias de la toma
    ]
    kpi, records, _ = _run(datos, date(2026, 1, 20), tmp_path,
        tolerancia_dias=2, min_dias_intervalo=1, ventana_reciente_dias=365,
        umbral_minimo_consumo=0.2, max_antiguedad_lectura_dias=365)
    row = records[0]
    assert row["Metodo"] == "REAL"
    assert row["Contador Proyectado"] == 5000
    assert row["Dias Proyectados"] == 0


def test_sin_datos_cuando_no_hay_historial_previo(tmp_path):
    # Solo hay lecturas FUTURAS a la fecha de toma -> no hay base para
    # proyectar -> Metodo == "SIN DATOS", contador proyectado None.
    datos = [HEADER, COLS,
        ["X", "S6", "A", "15/02/2026", "Lectura", "Mono", 1000],
    ]
    kpi, records, _ = _run(datos, date(2026, 1, 1), tmp_path,
        tolerancia_dias=2, min_dias_intervalo=1, ventana_reciente_dias=365,
        umbral_minimo_consumo=0.2, max_antiguedad_lectura_dias=365)
    row = records[0]
    assert row["Metodo"] == "SIN DATOS"
    assert row["Contador Proyectado"] is None


def test_ventana_reciente_descarta_intervalos_viejos(tmp_path):
    # Con >=2 lecturas dentro de la ventana reciente, el consumo se calcula
    # SOLO sobre esa ventana, ignorando lecturas historicas mas antiguas con
    # una tasa de consumo distinta (mucho mas alta en este caso).
    datos = [HEADER, COLS,
        ["X", "S7", "A", "01/01/2025", "Lectura", "Mono", 0],
        ["X", "S7", "A", "01/02/2025", "Lectura", "Mono", 30000],  # 1000/dia, vieja -> descartada
        ["X", "S7", "A", "01/01/2026", "Lectura", "Mono", 100000],
        ["X", "S7", "A", "11/01/2026", "Lectura", "Mono", 100100],  # 10/dia, dentro de ventana
    ]
    kpi, records, _ = _run(datos, date(2026, 1, 21), tmp_path,
        tolerancia_dias=2, min_dias_intervalo=1, ventana_reciente_dias=30,
        umbral_minimo_consumo=0.2, max_antiguedad_lectura_dias=3650)
    row = records[0]
    assert row["Consumo Diario Promedio"] == 10.0
    assert row["Contador Proyectado"] == 100200  # 100100 + 10*10, no 1000/dia
