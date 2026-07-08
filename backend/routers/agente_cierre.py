"""Router de "Agente de cierre" -- auditoria de incidentes de servicio tecnico
antes de habilitar su cierre. Migrado desde la app Flask standalone del mismo
nombre: misma logica de negocio (services/agente_cierre/*), transportada como
JSON en vez de HTML server-rendered, y con el resultado de cada auditoria
persistido en Postgres (antes vivia en un cache sqlite local en disco).

Es el primer APIRouter de este backend (el resto de main.py son endpoints
flat) -- se justifica por el tamano de este modulo (8 endpoints con logica
pesada: SOAP + scraping + IA de vision).
"""

import base64
import json
import threading

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from database import SessionLocal, get_db
from services.agente_cierre import gemini_extract as vision_mod
from services.agente_cierre.audit import auditar_incidente
from services.agente_cierre.soap_client import SoapClient
from services.agente_cierre.web_client import WebAgentesClient

# Usa Gemini (gemini-2.5-pro) en vez de Claude Sonnet 5 -- cambiado el
# 2026-07-08 por falta de credito en la cuenta de Anthropic. Para volver a
# Anthropic, cambiar este import a "from services.agente_cierre import
# vision_extract as vision_mod".
extract_planilla_data = vision_mod.extract_planilla_data

router = APIRouter()

# Correctivo, Preventivo, Instalacion-Desinstalacion (ver services/agente_cierre,
# el WSDL filtra silenciosamente solo Correctivo si no se manda un IdTipo).
TIPOS_ID_LISTADO_PRINCIPAL = {"101", "102", "103"}

_soap = None
_web = None
_soap_lock = threading.Lock()
_web_lock = threading.Lock()


def _get_soap() -> SoapClient:
    global _soap
    if _soap is None:
        with _soap_lock:
            if _soap is None:
                _soap = SoapClient()
    return _soap


def _get_web() -> WebAgentesClient:
    global _web
    if _web is None:
        with _web_lock:
            if _web is None:
                _web = WebAgentesClient()
    return _web


# Catalogos (prestadores/estados) y listado de incidentes: cache simple en
# memoria de proceso, igual criterio que la app Flask original -- perderse en
# un redeploy es inofensivo, se vuelven a pedir al SOAP.
_cache_prestadores: dict | None = None
_cache_estados: list | None = None
_cache_incidentes: dict[tuple, list] = {}

# Auditorias en curso (para no lanzar dos veces la misma si el frontend
# refresca mientras corre) -- el resultado final se persiste en Postgres.
_jobs_en_curso: set[str] = set()
_jobs_lock = threading.Lock()


@router.get("/prestadores")
def get_prestadores():
    global _cache_prestadores
    if _cache_prestadores is None:
        raw = _get_soap()._svc.getTechnicians(tipoTecnico="")
        _cache_prestadores = json.loads(raw)
    return _cache_prestadores


@router.get("/estados")
def get_estados():
    global _cache_estados
    if _cache_estados is None:
        raw = _get_soap()._svc.getEstados()
        _cache_estados = json.loads(raw)
    return _cache_estados


@router.get("/incidentes")
def listar_incidentes(
    tecnico: str = "504",
    estado: str = "500",
    top: str = "10",
    refrescar: bool = False,
    db: Session = Depends(get_db),
):
    clave = (tecnico, estado, top)
    if refrescar or clave not in _cache_incidentes:
        crudos = _get_soap().get_operator_incidents(tecnico, id_estado=estado, top=top)
        _cache_incidentes[clave] = [i for i in crudos if i.get("tipo_id") in TIPOS_ID_LISTADO_PRINCIPAL]
    
    incidentes = _cache_incidentes[clave]
    if not incidentes:
        return []

    nros = [i["NroIncidente"] for i in incidentes]
    auditorias = db.query(
        models.AgenteCierreAuditoria.nro_incidente,
        models.AgenteCierreAuditoria.error,
        models.AgenteCierreAuditoria.check_fecha,
        models.AgenteCierreAuditoria.check_repuesto,
        models.AgenteCierreAuditoria.check_contador,
        models.AgenteCierreAuditoria.check_serie,
        models.AgenteCierreAuditoria.check_red,
        models.AgenteCierreAuditoria.autocierre_elegible,
        models.AgenteCierreAuditoria.autocierre_checks_bloqueantes,
    ).filter(
        models.AgenteCierreAuditoria.nro_incidente.in_(nros)
    ).all()

    auditorias_map = {}
    for a in auditorias:
        if a.error:
            auditorias_map[a.nro_incidente] = {
                "aprobado": False,
                "confianza": 0,
                "autocierre_elegible": None,
                "autocierre_checks_bloqueantes": [],
            }
        else:
            checks = [a.check_fecha, a.check_repuesto, a.check_contador, a.check_serie, a.check_red]
            ok_count = 0
            total_valid = 0
            for c in checks:
                if c:
                    status = c.get("status")
                    if status in ("OK", "N/A"):
                        ok_count += 1
                    total_valid += 1
            confianza = int((ok_count / total_valid) * 100) if total_valid > 0 else 100
            auditorias_map[a.nro_incidente] = {
                "aprobado": True,
                "confianza": confianza,
                "autocierre_elegible": a.autocierre_elegible,
                "autocierre_checks_bloqueantes": a.autocierre_checks_bloqueantes or [],
            }

    res = []
    for i in incidentes:
        i_copy = dict(i)
        nro = i_copy["NroIncidente"]
        info = auditorias_map.get(nro)
        if info:
            i_copy["analizado"] = True
            i_copy["aprobado"] = info["aprobado"]
            i_copy["confianza"] = info["confianza"]
            i_copy["autocierre_elegible"] = info["autocierre_elegible"]
            i_copy["autocierre_checks_bloqueantes"] = info["autocierre_checks_bloqueantes"]
        else:
            i_copy["analizado"] = False
            i_copy["aprobado"] = False
            i_copy["confianza"] = None
            i_copy["autocierre_elegible"] = None
            i_copy["autocierre_checks_bloqueantes"] = []
        res.append(i_copy)

    return res


def _fila_a_resultado(fila: "models.AgenteCierreAuditoria") -> dict:
    """Convierte una fila persistida al mismo shape de dict que devolvia
    auditar_incidente() en la app Flask original (que el frontend consume)."""
    if fila.error:
        return {"incidente": fila.nro_incidente, "error": fila.error}
    return {
        "incidente": fila.nro_incidente,
        "empresa": fila.empresa,
        "sucursal": fila.sucursal,
        "motivo": fila.motivo,
        "tecnico_id": fila.tecnico_id,
        "tecnico_nombre": fila.tecnico_nombre,
        "tipo_id": fila.tipo_id,
        "ya_cerrado": fila.ya_cerrado,
        "check_fecha": fila.check_fecha,
        "check_repuesto": fila.check_repuesto,
        "check_contador": fila.check_contador,
        "check_serie": fila.check_serie,
        "check_red": fila.check_red,
        "costo_extraccion_usd": fila.costo_extraccion_usd,
        "autocierre": {
            "elegible": fila.autocierre_elegible,
            "checks_bloqueantes": fila.autocierre_checks_bloqueantes or [],
            "excepciones_aplicadas": fila.autocierre_excepciones or [],
        } if fila.autocierre_elegible is not None else None,
        "fecha_crop_png_b64": fila.fecha_crop_png_b64,
        "contador_paginas_png_b64": fila.contador_paginas_png_b64 or [],
        "serie_paginas_png_b64": fila.serie_paginas_png_b64 or [],
    }


def _correr_auditoria_en_fondo(nro: str, planilla_previa: dict | None = None) -> None:
    def trabajo():
        db = SessionLocal()
        try:
            try:
                resultado = auditar_incidente(
                    nro, _get_soap(), _get_web(), extract_planilla_data, vision_mod=vision_mod,
                    planilla_previa=planilla_previa,
                )
            except Exception as exc:  # noqa: BLE001
                resultado = {"incidente": nro, "error": f"{type(exc).__name__}: {exc}"}

            db.query(models.AgenteCierreAuditoria).filter(
                models.AgenteCierreAuditoria.nro_incidente == nro
            ).delete()

            if "error" in resultado:
                fila = models.AgenteCierreAuditoria(nro_incidente=nro, error=resultado["error"])
            else:
                def _b64(b: bytes | None) -> str | None:
                    return base64.b64encode(b).decode("ascii") if b else None

                fila = models.AgenteCierreAuditoria(
                    nro_incidente=nro,
                    empresa=resultado.get("empresa"),
                    sucursal=resultado.get("sucursal"),
                    motivo=resultado.get("motivo"),
                    tecnico_id=str(resultado.get("tecnico_id")) if resultado.get("tecnico_id") is not None else None,
                    tecnico_nombre=resultado.get("tecnico_nombre"),
                    tipo_id=str(resultado.get("tipo_id")) if resultado.get("tipo_id") is not None else None,
                    ya_cerrado=bool(resultado.get("ya_cerrado")),
                    costo_extraccion_usd=resultado.get("costo_extraccion_usd", 0.0),
                    check_fecha=resultado.get("check_fecha"),
                    check_repuesto=resultado.get("check_repuesto"),
                    check_contador=resultado.get("check_contador"),
                    check_serie=resultado.get("check_serie"),
                    check_red=resultado.get("check_red"),
                    autocierre_elegible=(resultado.get("autocierre") or {}).get("elegible"),
                    autocierre_checks_bloqueantes=(resultado.get("autocierre") or {}).get("checks_bloqueantes"),
                    autocierre_excepciones=(resultado.get("autocierre") or {}).get("excepciones_aplicadas"),
                    planilla_extraida=resultado.get("_planilla_extraida"),
                    fecha_crop_png_b64=_b64(resultado.get("_fecha_crop_png")),
                    contador_paginas_png_b64=[_b64(p) for p in (resultado.get("_contador_paginas_png") or [])],
                    serie_paginas_png_b64=[_b64(p) for p in (resultado.get("_serie_paginas_png") or [])],
                )
                if resultado.get("costo_extraccion_usd"):
                    db.add(
                        models.AgenteCierreCostoLog(
                            nro_incidente=nro,
                            modelo=vision_mod.config.GEMINI_MODEL,
                            costo_usd=resultado["costo_extraccion_usd"],
                        )
                    )
            db.add(fila)
            db.commit()
        finally:
            db.close()
            with _jobs_lock:
                _jobs_en_curso.discard(nro)

    with _jobs_lock:
        if nro in _jobs_en_curso:
            return
        _jobs_en_curso.add(nro)
    threading.Thread(target=trabajo, daemon=True).start()


@router.post("/incidentes/{nro}/auditar")
def auditar(nro: str, db: Session = Depends(get_db)):
    existente = db.query(models.AgenteCierreAuditoria).filter(
        models.AgenteCierreAuditoria.nro_incidente == nro
    ).first()
    if existente is not None:
        return {"listo": True}
    _correr_auditoria_en_fondo(nro)
    return {"listo": False}


@router.get("/incidentes/{nro}")
def obtener_auditoria(nro: str, db: Session = Depends(get_db)):
    fila = db.query(models.AgenteCierreAuditoria).filter(
        models.AgenteCierreAuditoria.nro_incidente == nro
    ).first()
    if fila is None:
        with _jobs_lock:
            en_curso = nro in _jobs_en_curso
        if not en_curso:
            _correr_auditoria_en_fondo(nro)
        return {"listo": False}
    return {"listo": True, **_fila_a_resultado(fila)}


@router.post("/incidentes/{nro}/reauditar")
def reauditar(nro: str, db: Session = Depends(get_db)):
    # Si ya habia una auditoria previa (sin error), se reutiliza su
    # planilla_extraida -- auditar_incidente salteA la extraccion completa y
    # solo vuelve a consultar a la IA los campos que sigan dando REVISAR.
    existente = db.query(models.AgenteCierreAuditoria).filter(
        models.AgenteCierreAuditoria.nro_incidente == nro
    ).first()
    planilla_previa = existente.planilla_extraida if existente and not existente.error else None

    db.query(models.AgenteCierreAuditoria).filter(
        models.AgenteCierreAuditoria.nro_incidente == nro
    ).delete()
    db.commit()
    _correr_auditoria_en_fondo(nro, planilla_previa=planilla_previa)
    return {"listo": False}


class RepuestoBody(BaseModel):
    codigo: str


@router.post("/incidentes/{nro}/repuesto")
def cargar_repuesto(nro: str, body: RepuestoBody, db: Session = Depends(get_db)):
    codigo = body.codigo.strip()
    if not codigo:
        raise HTTPException(status_code=400, detail="Falta el codigo")

    resultado = _get_web().add_repuesto(nro, codigo)
    if resultado.get("status") == "OK":
        # Se borra el registro persistido: al volver a pedir /incidentes/{nro}
        # se relanza la auditoria (el check de repuesto debe pasar a OK ahora).
        db.query(models.AgenteCierreAuditoria).filter(
            models.AgenteCierreAuditoria.nro_incidente == nro
        ).delete()
        db.commit()
        return {"status": "OK"}
    return {"status": "ERROR", "message": resultado.get("message", "rechazado por el sistema")}


class CerrarBody(BaseModel):
    observaciones: str = ""


@router.post("/incidentes/{nro}/cerrar")
def cerrar_incidente(nro: str, body: CerrarBody, db: Session = Depends(get_db)):
    fila = db.query(models.AgenteCierreAuditoria).filter(
        models.AgenteCierreAuditoria.nro_incidente == nro
    ).first()
    if fila is None or fila.error:
        raise HTTPException(status_code=400, detail="No hay una auditoria valida para este incidente")

    observaciones = body.observaciones.strip() or "Cierre administrativo."
    resultado = _get_web().cerrar_incidente(
        nro=nro,
        tecnico_id=fila.tecnico_id,
        tipo_id=fila.tipo_id,
        tareas="Cierre administrativo del servicio tecnico.",
        observaciones=observaciones,
    )
    if resultado["status"] == "OK":
        fila.ya_cerrado = True
        db.commit()
        return {"status": "OK"}
    return {"status": "ERROR", "message": resultado.get("message", "error desconocido")}
