"use client"

import { useState, useEffect } from "react"
import Link from "next/link"
import { useParams, useSearchParams } from "next/navigation"
import { ArrowLeft, RotateCw, Loader2, AlertTriangle, ScanBarcode, CheckCircle2 } from "lucide-react"
import { PageShell } from "@/components/ui/page-shell"
import { PageHeader } from "@/components/ui/page-header"
import { Modal } from "@/components/ui/modal"
import { StatusCheckRow } from "../_components/status-check-row"
import { RecorteCollapsible } from "../_components/recorte-collapsible"
import { getCheckDigit } from "../_components/incidente-tabla"
import { AUDIT_STEPS, AuditandoCard } from "../_components/auditando-card"
import { useAuditoria } from "../_hooks/use-auditoria"
import { BLOQUEOS_LABELS, EXCEPCIONES_LABELS } from "../_lib/autocierre-labels"

const apiUrl = ""

export default function IncidenteDetallePage() {
  const params = useParams<{ nro: string }>()
  const nro = params.nro
  const searchParams = useSearchParams()
  const tecnico = searchParams?.get("tecnico") || ""
  const estado = searchParams?.get("estado") || "500"
  const top = searchParams?.get("top") || "10"
  const backUrl = `/servicio-tecnico/agente-cierre?tecnico=${tecnico}&estado=${estado}&top=${top}`
  const digit = getCheckDigit(nro)
  const webAgentesUrl = `https://webagentes.canaldirecto.com.ar/incidents/view/${nro}-${digit}`

  const { resultado, cargando, accionEnCurso, reauditar, cargarRepuesto, cerrar } = useAuditoria(apiUrl, nro)

  const [observaciones, setObservaciones] = useState(
    "Incidente auditado: fecha de cierre, contador de pagina y repuesto verificados contra la planilla adjunta."
  )
  const [confirmarCierre, setConfirmarCierre] = useState(false)
  const [confirmarRepuesto, setConfirmarRepuesto] = useState<string | null>(null)

  const [currentStep, setCurrentStep] = useState(0)
  const [segundos, setSegundos] = useState(0)

  useEffect(() => {
    if (!cargando) return
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCurrentStep(0)
    const interval = setInterval(() => {
      setCurrentStep(prev => (prev < AUDIT_STEPS.length - 1 ? prev + 1 : prev))
    }, 5500)
    return () => clearInterval(interval)
  }, [cargando])

  useEffect(() => {
    if (!cargando) return
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSegundos(0)
    const interval = setInterval(() => setSegundos(s => s + 1), 1000)
    return () => clearInterval(interval)
  }, [cargando])

  return (
    <PageShell>
      <div className="h-full overflow-y-auto custom-scrollbar flex flex-col px-4">
        <div className="m-auto w-full max-w-3xl flex flex-col gap-6 py-6">
          <Link
            href={backUrl}
            className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-muted-foreground hover:text-orange-500 transition-colors"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Volver al listado
          </Link>

          <PageHeader
            title={
              <>
                Incidente{" "}
                <a
                  href={webAgentesUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-orange-500 hover:text-orange-400 hover:underline"
                >
                  {nro}-{digit}
                </a>
              </>
            }
            description="Servicio Técnico · Agente de cierre"
          />

          {cargando && (
            <div className="w-full max-w-lg mx-auto py-8">
              <AuditandoCard segundos={segundos} currentStep={currentStep} />
            </div>
          )}

          {!cargando && resultado?.error && (
            <div className="p-6 rounded-3xl bg-destructive/10 border border-destructive/20 flex items-center gap-4 text-destructive">
              <AlertTriangle className="h-8 w-8 shrink-0" />
              <div>
                <p className="font-bold">{resultado.error}</p>
                <button onClick={reauditar} className="text-sm underline mt-1">Reintentar</button>
              </div>
            </div>
          )}

          {!cargando && resultado && !resultado.error && (
            <>
              <div className="p-6 rounded-3xl bg-card/30 border border-black/5 dark:border-white/10">
                <p className="font-bold text-lg mb-1">{resultado.motivo || ""}</p>
                <p className="text-sm text-muted-foreground mb-4">{resultado.empresa} / {resultado.sucursal}</p>

                {resultado.ya_cerrado && (
                  <div className="mb-4 p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-500 text-sm font-bold">
                    Este incidente ya tiene una instancia &quot;Cerrado&quot; registrada.
                  </div>
                )}

                {!resultado.ya_cerrado && resultado.autocierre && (
                  <div
                    className={`mb-4 p-4 rounded-2xl border text-sm flex flex-col gap-1.5 ${
                      resultado.autocierre.elegible
                        ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-500"
                        : "bg-amber-500/10 border-amber-500/20 text-amber-500"
                    }`}
                  >
                    <div className="flex items-center gap-2 font-bold">
                      {resultado.autocierre.elegible ? (
                        <CheckCircle2 className="h-4 w-4 shrink-0" />
                      ) : (
                        <AlertTriangle className="h-4 w-4 shrink-0" />
                      )}
                      {resultado.autocierre.elegible
                        ? "Candidato a cierre automático (modo simulado — no se ejecuta todavía)"
                        : `Requiere revisión manual: ${resultado.autocierre.checks_bloqueantes
                            .map(c => BLOQUEOS_LABELS[c] ?? c)
                            .join(", ")}`}
                    </div>
                    {resultado.autocierre.excepciones_aplicadas.length > 0 && (
                      <p className="text-xs font-normal opacity-80">
                        Excepciones aplicadas:{" "}
                        {resultado.autocierre.excepciones_aplicadas
                          .map(e => EXCEPCIONES_LABELS[e] ?? e)
                          .join(" · ")}
                      </p>
                    )}
                  </div>
                )}

                <StatusCheckRow titulo="1. Fecha" check={resultado.check_fecha} />
                <StatusCheckRow titulo="2. Repuesto" check={resultado.check_repuesto} />
                <StatusCheckRow titulo="3. Contador" check={resultado.check_contador} />
                <StatusCheckRow titulo="4. Nro. de Serie" check={resultado.check_serie} />
                <StatusCheckRow titulo="5. Red" check={resultado.check_red} />

                <p className="text-xs text-muted-foreground mt-4">
                  Costo de la extracción con IA para este incidente: USD {(resultado.costo_extraccion_usd ?? 0).toFixed(4)} · Auditoría completada en {segundos}s
                </p>
              </div>

              <div className="flex flex-col gap-4">
                <RecorteCollapsible
                  summary="Ver recorte de Fecha manuscrita (No coincide)"
                  descripcion='Check de fecha para revisar — recorte del campo "Fecha" manuscrito:'
                  imagenes={resultado.fecha_crop_png_b64 ? [resultado.fecha_crop_png_b64] : []}
                />
                <RecorteCollapsible
                  summary="Ver hojas de configuración del PDF (Contador no coincide)"
                  descripcion="Check de contador para revisar — páginas del PDF que no son la planilla manuscrita:"
                  imagenes={resultado.contador_paginas_png_b64 ?? []}
                />
                <RecorteCollapsible
                  summary="Ver hojas de configuración del PDF (Nro. de Serie no coincide)"
                  descripcion="Check de serie para revisar — páginas del PDF que no son la planilla manuscrita:"
                  imagenes={resultado.serie_paginas_png_b64 ?? []}
                />
              </div>

              {resultado.check_repuesto?.codigos_pendientes && resultado.check_repuesto.codigos_pendientes.length > 0 && !resultado.ya_cerrado && (
                <div className="p-6 rounded-3xl bg-card/30 border border-black/5 dark:border-white/10">
                  <p className="font-bold mb-3">Repuestos detectados en la planilla, sin cargar en el sistema:</p>
                  <div className="flex flex-col gap-2">
                    {resultado.check_repuesto.codigos_pendientes.map(codigo => (
                      <div key={codigo} className="flex items-center gap-3">
                        <code className="px-2 py-1 rounded-lg bg-black/5 dark:bg-white/10 text-xs">{codigo}</code>
                        <button
                          onClick={() => setConfirmarRepuesto(codigo)}
                          disabled={accionEnCurso}
                          className="h-9 px-4 bg-sky-500 text-white rounded-xl font-bold text-xs flex items-center gap-2 hover:opacity-90 transition-all disabled:opacity-50"
                        >
                          <ScanBarcode className="h-3.5 w-3.5" />
                          Cargar repuesto
                        </button>
                      </div>
                    ))}
                  </div>
                  <p className="text-xs text-muted-foreground mt-3">
                    Se registra vía el mismo endpoint que usa la web al escanear el código.
                  </p>
                </div>
              )}

              {!resultado.ya_cerrado && (
                <div className="p-6 rounded-3xl bg-card/30 border border-black/5 dark:border-white/10">
                  <p className="font-bold mb-1">Técnico que resolvió: {resultado.tecnico_nombre}</p>
                  <label className="text-[10px] font-black uppercase text-muted-foreground tracking-widest">Observaciones de cierre</label>
                  <textarea
                    rows={3}
                    value={observaciones}
                    onChange={e => setObservaciones(e.target.value)}
                    className="w-full mt-2 p-4 rounded-2xl border border-black/5 dark:border-white/10 bg-black/[0.02] dark:bg-white/5 outline-none focus:border-orange-500/50 transition-all text-sm"
                  />
                  <button
                    onClick={() => setConfirmarCierre(true)}
                    disabled={accionEnCurso}
                    className="mt-4 h-12 px-8 bg-orange-500 text-white rounded-2xl font-black text-sm uppercase tracking-widest shadow-xl shadow-orange-500/20 hover:opacity-90 transition-all disabled:opacity-50"
                  >
                    Cerrar incidente
                  </button>
                </div>
              )}

              <button
                onClick={reauditar}
                className="self-start inline-flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-muted-foreground hover:text-orange-500 transition-colors"
              >
                <RotateCw className="h-3.5 w-3.5" />
                Re-auditar este incidente
              </button>
            </>
          )}
        </div>
      </div>

      <Modal
        isOpen={confirmarCierre}
        onClose={() => !accionEnCurso && setConfirmarCierre(false)}
        title="Cerrar incidente"
        maxWidth="max-w-sm"
      >
        <div className="flex flex-col items-center text-center gap-4">
          <p className="text-sm text-muted-foreground">
            ¿Confirmás el cierre del incidente <span className="font-bold text-foreground">{nro}</span>? Esta acción queda registrada en el sistema.
          </p>
          <div className="flex gap-3 w-full mt-2">
            <button
              onClick={() => setConfirmarCierre(false)}
              disabled={accionEnCurso}
              className="flex-1 h-12 rounded-2xl border font-bold text-sm hover:bg-muted/50 transition-colors"
            >
              Cancelar
            </button>
            <button
              onClick={async () => {
                const ok = await cerrar(observaciones)
                if (ok) setConfirmarCierre(false)
              }}
              disabled={accionEnCurso}
              className="flex-1 h-12 rounded-2xl bg-orange-500 text-white font-bold text-sm hover:opacity-90 transition-all flex items-center justify-center gap-2"
            >
              {accionEnCurso ? <Loader2 className="h-4 w-4 animate-spin" /> : "Confirmar"}
            </button>
          </div>
        </div>
      </Modal>

      <Modal
        isOpen={!!confirmarRepuesto}
        onClose={() => !accionEnCurso && setConfirmarRepuesto(null)}
        title="Cargar repuesto"
        maxWidth="max-w-sm"
      >
        <div className="flex flex-col items-center text-center gap-4">
          <p className="text-sm text-muted-foreground">
            ¿Cargar el repuesto con código <span className="font-bold text-foreground">{confirmarRepuesto}</span> en el incidente {nro}?
          </p>
          <div className="flex gap-3 w-full mt-2">
            <button
              onClick={() => setConfirmarRepuesto(null)}
              disabled={accionEnCurso}
              className="flex-1 h-12 rounded-2xl border font-bold text-sm hover:bg-muted/50 transition-colors"
            >
              Cancelar
            </button>
            <button
              onClick={async () => {
                if (confirmarRepuesto) await cargarRepuesto(confirmarRepuesto)
                setConfirmarRepuesto(null)
              }}
              disabled={accionEnCurso}
              className="flex-1 h-12 rounded-2xl bg-sky-500 text-white font-bold text-sm hover:opacity-90 transition-all flex items-center justify-center gap-2"
            >
              {accionEnCurso ? <Loader2 className="h-4 w-4 animate-spin" /> : "Confirmar"}
            </button>
          </div>
        </div>
      </Modal>
    </PageShell>
  )
}
