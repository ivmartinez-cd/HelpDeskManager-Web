import { type ReactNode } from "react"
import { Loader2, ScanBarcode, CheckCircle2 } from "lucide-react"

export const AUDIT_STEPS = [
  { id: 1, label: "Lectura de planilla firmada", desc: "Procesando el documento PDF/JPG cargado..." },
  { id: 2, label: "Extracción por Inteligencia Artificial", desc: "Analizando campos escritos a mano y firmas..." },
  { id: 3, label: "Auditoría de fecha y firma del cliente", desc: "Validando consistencia de la fecha de cierre..." },
  { id: 4, label: "Cruce de serie y contador de páginas", desc: "Comparando lecturas contra base de datos de equipos..." },
  { id: 5, label: "Conciliación de repuestos y validaciones", desc: "Buscando códigos de repuesto instalados..." }
]

interface AuditandoCardProps {
  segundos: number
  currentStep: number
  titulo?: string
  subtitulo?: string
  /** Contenido extra entre el subtítulo y la lista de pasos (ej. barra de progreso de un lote). */
  children?: ReactNode
}

/** Card de "auditoría en progreso" -- misma pieza visual para la auditoría de
 * un único incidente ([nro]/page.tsx) y para el modal de "Analizar todos"
 * (page.tsx), para que ambos flujos se sientan como la misma cosa. */
export function AuditandoCard({
  segundos,
  currentStep,
  titulo = "Auditando Incidente",
  subtitulo = "Analizando planilla de servicio con IA",
  children,
}: AuditandoCardProps) {
  return (
    <div className="relative overflow-hidden rounded-[2.5rem] border border-black/10 dark:border-white/10 bg-black/5 dark:bg-white/[0.02] backdrop-blur-xl p-8 md:p-10 shadow-2xl flex flex-col gap-6 items-center text-center">
      <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[9px] font-black uppercase tracking-widest bg-orange-500/10 text-orange-500 border border-orange-500/20 animate-pulse">
        Auditoría en Progreso · {segundos}s
      </div>

      <div className="relative h-24 w-24 flex items-center justify-center">
        <div className="absolute inset-0 rounded-full border-2 border-orange-500/10 animate-ping duration-1000" />
        <div className="absolute inset-0 rounded-full border-4 border-dashed border-orange-500/30 animate-spin [animation-duration:10s]" />
        <div className="absolute inset-2 rounded-full border-4 border-orange-500 border-t-transparent animate-spin" />
        <div className="h-10 w-10 rounded-full bg-orange-500/10 border border-orange-500/30 flex items-center justify-center text-orange-500">
          <ScanBarcode className="h-5 w-5 animate-pulse" />
        </div>
      </div>

      <div className="mb-2">
        <h3 className="font-black text-lg uppercase tracking-tight text-foreground mb-1">{titulo}</h3>
        <p className="text-[11px] text-muted-foreground max-w-xs mx-auto uppercase tracking-wider font-bold">
          {subtitulo}
        </p>
      </div>

      {children}

      <div className="w-full flex flex-col gap-3.5 border-t border-black/5 dark:border-white/5 pt-6 text-left">
        {AUDIT_STEPS.map((step, idx) => {
          const isCompleted = idx < currentStep
          const isActive = idx === currentStep

          return (
            <div
              key={step.id}
              className={`flex items-start gap-3 transition-all duration-300 ${
                isActive ? "opacity-100 scale-100" : isCompleted ? "opacity-90 scale-95" : "opacity-30 scale-95"
              }`}
            >
              <div className="mt-0.5 shrink-0">
                {isCompleted ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                ) : isActive ? (
                  <Loader2 className="h-4 w-4 text-orange-500 animate-spin" />
                ) : (
                  <div className="h-4 w-4 rounded-full border-2 border-muted-foreground/30" />
                )}
              </div>
              <div className="flex-1">
                <p className={`text-xs font-bold ${isActive ? "text-foreground" : "text-muted-foreground"}`}>
                  {step.label}
                </p>
                {isActive && (
                  <p className="text-[10px] text-muted-foreground/80 mt-0.5 animate-in fade-in slide-in-from-top-1 duration-300">
                    {step.desc}
                  </p>
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
