"use client"

import { useState, useEffect } from "react"
import { ChevronDown, RefreshCw, Play } from "lucide-react"
import { PageShell } from "@/components/ui/page-shell"
import { PageHeader } from "@/components/ui/page-header"
import { IncidenteTabla } from "./_components/incidente-tabla"
import { AUDIT_STEPS, AuditandoCard } from "./_components/auditando-card"
import { useIncidentes } from "./_hooks/use-incidentes"
import { toast } from "@/hooks/use-toast"

const apiUrl = ""

export default function AgenteCierrePage() {
  const p = useIncidentes(apiUrl)

  const [isAnalyzingAll, setIsAnalyzingAll] = useState(false)
  const [analyzingProgress, setAnalyzingProgress] = useState({ current: 0, total: 0, currentNro: "" })
  const [segundos, setSegundos] = useState(0)
  const [currentStep, setCurrentStep] = useState(0)

  useEffect(() => {
    if (!isAnalyzingAll) return
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSegundos(0)
    const interval = setInterval(() => setSegundos(s => s + 1), 1000)
    return () => clearInterval(interval)
  }, [isAnalyzingAll])

  useEffect(() => {
    if (!isAnalyzingAll) return
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCurrentStep(0)
    const interval = setInterval(() => {
      setCurrentStep(prev => (prev < AUDIT_STEPS.length - 1 ? prev + 1 : prev))
    }, 5500)
    return () => clearInterval(interval)
  }, [isAnalyzingAll, analyzingProgress.currentNro])

  const analizarTodos = async () => {
    const noAnalizados = p.incidentes.filter(inc => !inc.analizado)
    if (noAnalizados.length === 0) {
      toast("Todos los incidentes ya están analizados", "success")
      return
    }

    setIsAnalyzingAll(true)
    setAnalyzingProgress({ current: 0, total: noAnalizados.length, currentNro: "" })

    for (let i = 0; i < noAnalizados.length; i++) {
      const inc = noAnalizados[i]
      setAnalyzingProgress(prev => ({ ...prev, current: i + 1, currentNro: inc.NroIncidente }))

      try {
        await fetch(`${apiUrl}/api/agente-cierre/incidentes/${inc.NroIncidente}/auditar`, { method: "POST" })
        
        let listo = false
        const maxAttempts = 30
        let attempts = 0
        while (!listo && attempts < maxAttempts) {
          await new Promise(resolve => setTimeout(resolve, 2000))
          const res = await fetch(`${apiUrl}/api/agente-cierre/incidentes/${inc.NroIncidente}`)
          const data = await res.json()
          if (data.listo) {
            listo = true
          }
          attempts++
        }
      } catch (err) {
        console.error(`Error auditando ${inc.NroIncidente}`, err)
      }
    }

    setIsAnalyzingAll(false)
    toast("Análisis en lote completado con éxito", "success")
    p.actualizar()
  }

  return (
    <PageShell>
      <div className="h-full overflow-y-auto custom-scrollbar flex flex-col px-4">
        <div className="m-auto w-full max-w-[1600px] flex flex-col gap-6 py-6">
          <PageHeader
            title="Agente de Cierre"
            description="Audita un incidente contra la planilla de servicio técnico antes de habilitar su cierre."
          />

          <div className="flex flex-col md:flex-row items-center gap-2 w-full max-w-5xl mx-auto">
            <div className="relative w-full md:w-auto flex-1">
              <select
                className="w-full h-10 pl-4 pr-8 rounded-xl border border-black/5 dark:border-white/10 bg-black/[0.02] dark:bg-white/5 text-neutral-900 dark:text-white outline-none focus:border-orange-500/50 transition-all appearance-none font-bold text-[10px] tracking-widest uppercase cursor-pointer"
                value={p.tecnico}
                onChange={e => p.setTecnico(e.target.value)}
              >
                <option className="bg-white dark:bg-zinc-900 text-black dark:text-white" value="">
                  Seleccione prestador
                </option>
                {Object.keys(p.prestadores).length === 0 && p.tecnico && (
                  <option className="bg-white dark:bg-zinc-900 text-black dark:text-white" value={p.tecnico}>
                    ID {p.tecnico}
                  </option>
                )}
                {Object.entries(p.prestadores)
                  .filter(([_, nombre]) => nombre.trim().toUpperCase().startsWith("PST"))
                  .sort((a, b) => a[1].localeCompare(b[1]))
                  .map(([id, nombre]) => (
                    <option className="bg-white dark:bg-zinc-900 text-black dark:text-white" key={id} value={id}>
                      {nombre}
                    </option>
                  ))}
              </select>
              <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 h-3 w-3 text-muted-foreground pointer-events-none" />
            </div>
            <div className="relative w-full md:w-auto">
              <select
                className="w-full h-10 pl-4 pr-8 rounded-xl border border-black/5 dark:border-white/10 bg-black/[0.02] dark:bg-white/5 text-neutral-900 dark:text-white outline-none focus:border-orange-500/50 transition-all appearance-none font-bold text-[10px] tracking-widest uppercase cursor-pointer"
                value={p.estado}
                onChange={e => p.setEstado(e.target.value)}
              >
                {p.estados.length === 0 && (
                  <option className="bg-white dark:bg-zinc-900 text-black dark:text-white" value={p.estado}>
                    ID {p.estado}
                  </option>
                )}
                {p.estados.map(est => (
                  <option className="bg-white dark:bg-zinc-900 text-black dark:text-white" key={est.id} value={est.id}>
                    {est.Nombre}
                  </option>
                ))}
              </select>
              <ChevronDown className="absolute right-3 top-1/2 -translate-y-1/2 h-3 w-3 text-muted-foreground pointer-events-none" />
            </div>
            <div className="flex items-center gap-2 border border-black/5 dark:border-white/10 bg-black/[0.02] dark:bg-white/5 px-3 rounded-xl h-10 w-full md:w-auto">
              <span className="text-[10px] font-black uppercase tracking-widest text-muted-foreground select-none">Top</span>
              <input
                type="text"
                value={p.top}
                onChange={e => p.setTop(e.target.value)}
                className="w-10 h-full bg-transparent outline-none font-bold text-[10px] tracking-widest uppercase text-center border-none text-neutral-900 dark:text-white"
                placeholder="Top"
              />
            </div>
            <button
              onClick={p.buscar}
              className="w-full md:w-auto h-10 px-6 bg-orange-500 text-white rounded-xl font-black text-[10px] uppercase tracking-widest shadow-lg shadow-orange-500/20 hover:opacity-90 transition-all"
            >
              Buscar
            </button>
            <button
              onClick={p.actualizar}
              className="w-full md:w-auto h-10 px-4 bg-secondary/50 hover:bg-secondary rounded-xl font-bold text-[10px] uppercase tracking-widest flex items-center justify-center gap-2 transition-all"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Actualizar
            </button>
            {p.tecnico && p.incidentes.length > 0 && (
              <button
                onClick={analizarTodos}
                disabled={isAnalyzingAll || p.isLoading || p.incidentes.filter(inc => !inc.analizado).length === 0}
                className="w-full md:w-auto h-10 px-4 bg-neutral-900 hover:bg-neutral-800 dark:bg-neutral-800 dark:hover:bg-neutral-700 disabled:opacity-50 disabled:cursor-not-allowed border border-black/10 dark:border-white/10 text-white rounded-xl font-black text-[10px] uppercase tracking-widest flex items-center justify-center gap-2 transition-all shadow-md"
              >
                <Play className="h-3.5 w-3.5 text-orange-500 fill-orange-500" />
                Analizar todos
              </button>
            )}
          </div>

          {!p.tecnico ? (
            <div className="w-full flex flex-col items-center justify-center border-2 border-dashed rounded-[3rem] border-black/5 dark:border-white/5 bg-black/[0.01] dark:bg-white/[0.01] p-16 text-center">
              <h3 className="text-2xl font-black mb-2 uppercase tracking-tighter">Seleccione prestador</h3>
              <p className="text-muted-foreground font-medium uppercase text-xs tracking-widest">
                Por favor, elija un prestador del menú superior para comenzar.
              </p>
            </div>
          ) : p.isLoading ? (
            <div className="w-full flex items-center justify-center py-16 text-muted-foreground text-xs uppercase tracking-widest font-bold">
              Cargando incidentes...
            </div>
          ) : (
            <IncidenteTabla
              incidentes={p.incidentes}
              tecnico={p.tecnico}
              estado={p.estado}
              top={p.top}
            />
          )}
        </div>
      </div>

      {isAnalyzingAll && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-md z-50 flex items-center justify-center p-4">
          <div className="w-full max-w-lg">
            <AuditandoCard
              segundos={segundos}
              currentStep={currentStep}
              titulo="Analizando Todos"
              subtitulo={`Incidente ${analyzingProgress.currentNro} (${analyzingProgress.current} de ${analyzingProgress.total})`}
            >
              <div className="w-full flex flex-col gap-3">
                <div className="w-full bg-white/5 border border-black/10 dark:border-white/10 rounded-full h-3 overflow-hidden p-0.5">
                  <div
                    className="bg-gradient-to-r from-orange-500 to-amber-500 h-full rounded-full transition-all duration-500"
                    style={{ width: `${(analyzingProgress.current / analyzingProgress.total) * 100}%` }}
                  />
                </div>
                <p className="text-xs text-muted-foreground max-w-xs mx-auto">
                  Procesando secuencialmente cada planilla con Inteligencia Artificial para evitar límites de tasa. No cierres ni recargues esta pestaña.
                </p>
              </div>
            </AuditandoCard>
          </div>
        </div>
      )}
    </PageShell>
  )
}
