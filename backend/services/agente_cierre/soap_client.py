import json

from zeep import Client

from . import config


class SoapClient:
    def __init__(self):
        self._client = Client(config.WSDL_URL)
        self._svc = self._client.create_service(config.SOAP_BINDING, config.SOAP_ENDPOINT)

    def get_operator_incidents(self, id_tecnico, id_estado="500", top="10", **filtros):
        """IdTipo="" (vacio) hace que el servidor filtre SILENCIOSAMENTE solo
        tipo_id=101 (Correctivo) -- comportamiento no documentado, verificado
        empiricamente: con IdTipo vacio, 100/100 incidentes de muestra eran
        Correctivo; con cualquier valor no vacio (incluso uno invalido como
        "999999NOEXISTE"), aparecen tambien Preventivo, Instalacion-Desinstalacion,
        etc. -- o sea que el parametro en si NO filtra de verdad del lado del
        servidor, solo activa o desactiva el default de "solo Correctivo". Por
        eso aca siempre se manda un valor no vacio (no importa cual), y el
        filtro real por tipo -- si hace falta -- se hace en Python sobre el
        campo "Tipo"/"tipo_id" de cada incidente devuelto.
        """
        raw = self._svc.getOperatorIncidents(
            IdTecnico=str(id_tecnico),
            IdEmpresa=str(filtros.get("id_empresa", "")),
            IdSucursal=str(filtros.get("id_sucursal", "")),
            IdSector=str(filtros.get("id_sector", "")),
            IdEstado=str(id_estado),
            IdZona=str(filtros.get("id_zona", "")),
            OrderBy=str(filtros.get("order_by", "")),
            Top=str(top),
            IdTipo=str(filtros.get("id_tipo") or "TODOS"),
        )
        return [d["Incident"] for d in json.loads(raw)]

    def get_incident_by_number(self, nro):
        raw = self._svc.getIncidentByNumber(nro=str(nro))
        return json.loads(raw)["Incident"]

    def get_incident_details(self, nro):
        """Devuelve el motivo/descripcion de la falla reportada (campo 'Descripcion')."""
        raw = self._svc.getIncidentDetails(id=str(nro))
        detalles = json.loads(raw)
        if not detalles:
            return None
        return detalles[0].get("Detail", {}).get("Descripcion")

    def get_incident_instances(self, nro, top="10"):
        raw = self._svc.getIncidentInstances(id=str(nro), top=str(top))
        return [d["Instance"] for d in json.loads(raw)]

    def get_incident_jobs(self, nro):
        raw = self._svc.getIncidentJobs(id=str(nro))
        return [d["Job"] for d in json.loads(raw)]

    def get_incident_replacements(self, nro):
        raw = self._svc.getIncidentReplacements(id=str(nro))
        return [d["Replacement"] for d in json.loads(raw)]

    def get_counters(self, id_maquina):
        raw = self._svc.getCounters(IdMaquina=str(id_maquina))
        return [d["Counter"] for d in json.loads(raw)]
