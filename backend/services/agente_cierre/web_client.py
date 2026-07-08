import json
import re
from datetime import datetime

import requests

from . import config
from .check_digit import visit_id


class WebAgentesError(RuntimeError):
    pass


class WebAgentesClient:
    def __init__(self, user=None, password=None):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": config.USER_AGENT})
        self._user = user or config.WEBAGENTES_USER
        self._password = password or config.WEBAGENTES_PASS
        self._logged_in = False

    def login(self):
        if not self._user or not self._password:
            raise WebAgentesError(
                "Faltan credenciales: seteá WEBAGENTES_USER y WEBAGENTES_PASS (env vars o .env)"
            )
        resp = self.session.post(
            f"{config.WEBAGENTES_BASE}/users/login",
            data={
                "_method": "POST",
                "data[User][username]": self._user,
                "data[User][password]": self._password,
                "commit": "Iniciar Sesión",
            },
        )
        resp.raise_for_status()
        if "logout" not in resp.text:
            raise WebAgentesError("Login a WebAgentes fallido (revisar usuario/clave)")
        self._logged_in = True

    def _ensure_login(self):
        if not self._logged_in:
            self.login()

    def get_incident_view_html(self, nro) -> str:
        self._ensure_login()
        vid = visit_id(nro)
        resp = self.session.get(f"{config.WEBAGENTES_BASE}/incidents/view/{vid}")
        resp.raise_for_status()
        if "desconocido" in resp.text:
            raise WebAgentesError(
                f"No se pudo resolver la vista para {vid} (¿dígito verificador incorrecto o incidente inexistente?)"
            )
        return resp.text

    def list_attachments(self, nro) -> list[str]:
        html = self.get_incident_view_html(nro)
        files = sorted(set(re.findall(r'files/webagentes/incidents/([^"]+)', html)))
        return files

    def download_attachment(self, filename: str) -> bytes:
        self._ensure_login()
        resp = self.session.get(f"{config.WEBAGENTES_BASE}/files/webagentes/incidents/{filename}")
        resp.raise_for_status()
        return resp.content

    def add_repuesto(self, nro, codigo_barras: str) -> dict:
        """Registra un repuesto vía el mismo endpoint que usa la UI web.

        Devuelve {"status": "OK", "nroRepuesto": ..., "descripcion": ...} en éxito,
        o {"status": "RECHAZADO", "message": ...} si el código no es de tipo Repuesto (ej. un Insumo).
        """
        self._ensure_login()
        resp = self.session.post(
            f"{config.WEBAGENTES_BASE}/incidents/addRepuesto/{nro}",
            data={"data[Incident][NroRepuesto]": codigo_barras},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        resp.raise_for_status()
        text = resp.text.strip()
        if text.startswith("{"):
            return json.loads(text)
        return {"status": "RECHAZADO", "message": text}

    def obtener_fecha_actual_servidor(self, nro) -> str | None:
        """Scrapea el valor "actual" (formato DD/MM/YYYY HH:MM) que la propia
        pagina de WebAgentes precarga en el campo Fecha del formulario de
        nueva instancia -- es EXACTAMENTE lo que el servidor considera "ahora"
        en este momento (mismo valor que usa como maxDate del datepicker).

        Se usa para el cierre en vez de datetime.now() de la maquina local:
        confirmado (incidente 839422) que el servidor rechaza el cierre con
        "la fecha no puede ser a futuro" si la fecha enviada no coincide con
        lo que el server considera "ahora" -- una fecha POSTERIOR a la de
        Finalizado debe funcionar, una ANTERIOR no deberia dejar (regla de
        negocio normal), pero como no hay garantia de que el reloj de esta
        maquina coincida exactamente con el del servidor, la forma robusta es
        preguntarle al servidor directamente en vez de calcularlo nosotros.
        """
        html = self.get_incident_view_html(nro)
        m = re.search(r'id="dtp-fecha"[^>]*value="([^"]+)"', html)
        return m.group(1) if m else None

    def cerrar_incidente(self, nro, tecnico_id, tipo_id, tareas: str, observaciones: str, fecha: str | None = None) -> dict:
        """Cierra un incidente: agrega una instancia nueva con estado_id=600 (Cerrado).

        Mecanismo confirmado y probado en el proyecto original. Detalles
        importantes:
        - NO mandar header X-Requested-With: con ese header el servidor responde 200
          con body vacio, sin ninguna pista si algo salio mal.
        - tecnico_id es obligatorio a nivel de base de datos aunque el formulario lo
          deshabilite visualmente para este estado -- usar el tecnico que ya tiene
          asignado el incidente, nunca dejarlo vacio.
        - El parametro "fecha" (formato "DD/MM/YYYY HH:MM"): si no se pasa, se
          intenta obtener con obtener_fecha_actual_servidor() (la fecha que el
          propio servidor considera "ahora"); si eso falla, recien ahi se cae a
          datetime.now() de la maquina local como ultimo recurso.
        """
        self._ensure_login()
        fecha_cierre = fecha or self.obtener_fecha_actual_servidor(nro) or datetime.now().strftime("%d/%m/%Y %H:%M")
        payload = {
            "_method": "POST",
            "data[Incident][estado_id]": "600",
            "data[Incident][Fecha]": fecha_cierre,
            "data[Incident][tareas]": tareas,
            "data[Incident][observaciones]": observaciones,
            "data[Incident][id]": str(nro),
            "data[Incident][tipo_id]": str(tipo_id),
            "data[Incident][tecnico_id]": str(tecnico_id),
            "data[Incident][ContadorMono]": "",
            "data[Incident][impresora_operativa]": "0",
            "data[Incident][tiempoestimado]": "",
        }
        resp = self.session.post(
            f"{config.WEBAGENTES_BASE}/incidents/addInstance",
            data=payload,
            headers={"Referer": f"{config.WEBAGENTES_BASE}/incidents"},
        )
        resp.raise_for_status()
        m = re.search(r'id="flashMessage" class="message">([^<]+)<', resp.text)
        if m:
            return {"status": "ERROR", "message": m.group(1)}
        return {"status": "OK", "fecha": fecha_cierre}
