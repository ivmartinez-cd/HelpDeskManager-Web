from sqlalchemy import Column, Integer, String, DateTime, Boolean, Float, Text, JSON, UniqueConstraint
from database import Base
import datetime


class FTPClient(Base):
    __tablename__ = "ftp_clients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    host = Column(String)
    user = Column(String)
    password = Column(String)
    path = Column(String, default="/")
    pattern = Column(String, default="PrinterMonitorClient.db3.*")


class ResourceLink(Base):
    __tablename__ = "resource_links"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    url = Column(String)
    category = Column(String, default="Otros")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(
        DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )


class MeterClientConfig(Base):
    __tablename__ = "meter_client_configs"

    id = Column(Integer, primary_key=True, index=True)
    source = Column(String, index=True)  # "sds" | "ers"
    customer_id = Column(String, index=True)
    customer_name = Column(String)
    suma_color = Column(Boolean, default=False)
    updated_at = Column(
        DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )

    __table_args__ = (
        UniqueConstraint("source", "customer_id", name="uq_meter_client_source_customer"),
    )


class AgenteCierreAuditoria(Base):
    """Resultado persistido de auditar_incidente() para un incidente puntual.

    Reemplaza el cache sqlite local (cache_panel/auditoria) que usaba la app
    Flask original -- ahora vive en Postgres para sobrevivir a los redeploys
    del backend (deploy.yml re-despliega en cada push a main).
    """

    __tablename__ = "agente_cierre_auditorias"

    nro_incidente = Column(String, primary_key=True, index=True)
    empresa = Column(String, nullable=True)
    sucursal = Column(String, nullable=True)
    motivo = Column(String, nullable=True)
    tecnico_id = Column(String, nullable=True)
    tecnico_nombre = Column(String, nullable=True)
    tipo_id = Column(String, nullable=True)
    ya_cerrado = Column(Boolean, default=False)
    costo_extraccion_usd = Column(Float, default=0.0)

    check_fecha = Column(JSON, nullable=True)
    check_repuesto = Column(JSON, nullable=True)
    check_contador = Column(JSON, nullable=True)
    check_serie = Column(JSON, nullable=True)
    check_red = Column(JSON, nullable=True)

    # Datos extraidos por la IA (fecha/contador/serie/paginas clasificadas) de
    # la ULTIMA corrida -- se reutiliza en un "re-auditar" para no repetir la
    # extraccion completa: solo se vuelve a consultar a la IA el/los campos
    # cuyo check haya dado REVISAR. Ver audit.auditar_incidente(planilla_previa=...).
    planilla_extraida = Column(JSON, nullable=True)

    # Evaluacion (sin ejecutar nada, dry-run) del motor de reglas de
    # cierre automatico -- ver AUTOCIERRE_REGLAS.md y services/agente_cierre/autocierre.py.
    autocierre_elegible = Column(Boolean, nullable=True)
    autocierre_checks_bloqueantes = Column(JSON, nullable=True)  # lista de codigos, ej. ["serie"]
    autocierre_excepciones = Column(JSON, nullable=True)  # lista de codigos, ej. ["red_ausente"]

    # Recortes de imagen (PNG en base64) para que el operador revise el dato
    # cuando el check correspondiente no dio OK -- None/vacio si no aplica.
    fecha_crop_png_b64 = Column(Text, nullable=True)
    contador_paginas_png_b64 = Column(JSON, nullable=True)  # lista de strings base64
    serie_paginas_png_b64 = Column(JSON, nullable=True)  # lista de strings base64

    error = Column(Text, nullable=True)  # si auditar_incidente() no pudo completarse

    creado_en = Column(DateTime, default=datetime.datetime.utcnow)
    actualizado_en = Column(
        DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow
    )


class AgenteCierreCostoLog(Base):
    """Historial consultable del costo en USD de cada llamada a la IA de
    extraccion/reverificacion de planillas -- complementa (no reemplaza) el
    CSV local que ya escribe services/agente_cierre/vision_extract.py.
    """

    __tablename__ = "agente_cierre_costo_log"

    id = Column(Integer, primary_key=True, index=True)
    nro_incidente = Column(String, index=True)
    modelo = Column(String)
    tokens_entrada = Column(Integer, default=0)
    tokens_salida = Column(Integer, default=0)
    costo_usd = Column(Float, default=0.0)
    creado_en = Column(DateTime, default=datetime.datetime.utcnow)
