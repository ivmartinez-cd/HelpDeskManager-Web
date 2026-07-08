import Link from "next/link"
import type { Incidente } from "../_hooks/use-incidentes"
import { BLOQUEOS_LABELS } from "../_lib/autocierre-labels"

export function getCheckDigit(nro: string): number {
  const digits = nro.split("").map(Number);
  let oddSum = 0;
  let evenSum = 0;
  for (let i = 0; i < digits.length; i++) {
    if (i % 2 === 0) {
      oddSum += digits[i];
    } else {
      evenSum += digits[i];
    }
  }
  const total = oddSum * 3 + evenSum;
  return (10 - (total % 10)) % 10;
}

export function IncidenteTabla({
  incidentes,
  tecnico,
  estado,
  top
}: {
  incidentes: Incidente[]
  tecnico: string
  estado: string
  top: string
}) {
  if (incidentes.length === 0) {
    return (
      <div className="w-full flex flex-col items-center justify-center border-2 border-dashed rounded-[3rem] border-black/5 dark:border-white/5 bg-black/[0.01] dark:bg-white/[0.01] p-16 text-center">
        <h3 className="text-2xl font-black mb-2 uppercase tracking-tighter">Sin incidentes</h3>
        <p className="text-muted-foreground font-medium uppercase text-xs tracking-widest">
          No hay incidentes para este prestador/estado.
        </p>
      </div>
    )
  }

  return (
    <div className="w-full overflow-x-auto rounded-2xl border border-black/5 dark:border-white/10 bg-card/30">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-[10px] font-black uppercase tracking-widest text-muted-foreground border-b border-black/5 dark:border-white/10">
            <th className="px-4 py-3">Nro</th>
            <th className="px-4 py-3">Tipo</th>
            <th className="px-4 py-3">Motivo</th>
            <th className="px-4 py-3">Sucursal</th>
            <th className="px-4 py-3">Fecha</th>
            <th className="px-4 py-3 text-center">Confianza</th>
            <th className="px-4 py-3 text-center">Auto-cierre</th>
            <th className="px-4 py-3 text-right">Acción</th>
          </tr>
        </thead>
        <tbody>
          {incidentes.map(inc => {
            const digit = getCheckDigit(inc.NroIncidente)
            const webAgentesUrl = `https://webagentes.canaldirecto.com.ar/incidents/view/${inc.NroIncidente}-${digit}`

            return (
              <tr key={inc.NroIncidente} className="border-b border-black/5 dark:border-white/10 last:border-b-0 hover:bg-black/[0.02] dark:hover:bg-white/5 transition-colors">
                <td className="px-4 py-3">
                  <a
                    href={webAgentesUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-bold text-orange-500 hover:text-orange-400 hover:underline"
                  >
                    {inc.NroIncidente}-{digit}
                  </a>
                </td>
                <td className="px-4 py-3">{inc.Tipo ?? ""}</td>
                <td className="px-4 py-3">{inc.Motivo ?? ""}</td>
                <td className="px-4 py-3">{inc.Sucursal ?? ""}</td>
                <td className="px-4 py-3">{inc.Fecha ?? ""}</td>
                <td className="px-4 py-3 text-center">
                  {inc.analizado && inc.confianza !== undefined && inc.confianza !== null ? (
                    <span
                      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-black tracking-wider ${
                        inc.confianza === 100
                          ? "bg-emerald-500/10 text-emerald-500 border border-emerald-500/20"
                          : inc.confianza >= 80
                          ? "bg-blue-500/10 text-blue-500 border border-blue-500/20"
                          : inc.confianza >= 60
                          ? "bg-amber-500/10 text-amber-500 border border-amber-500/20"
                          : "bg-rose-500/10 text-rose-500 border border-rose-500/20"
                      }`}
                    >
                      {inc.confianza}%
                    </span>
                  ) : (
                    <span className="text-muted-foreground/30 text-xs font-bold select-none">—</span>
                  )}
                </td>
                <td className="px-4 py-3 text-center">
                  {inc.analizado && inc.autocierre_elegible === true ? (
                    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-black tracking-wider bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
                      Candidato
                    </span>
                  ) : inc.analizado && inc.autocierre_elegible === false ? (
                    <span
                      title={`Requiere revisión: ${(inc.autocierre_checks_bloqueantes ?? [])
                        .map(c => BLOQUEOS_LABELS[c] ?? c)
                        .join(", ")}`}
                      className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-black tracking-wider bg-amber-500/10 text-amber-500 border border-amber-500/20 cursor-help"
                    >
                      {(inc.autocierre_checks_bloqueantes ?? []).map(c => BLOQUEOS_LABELS[c] ?? c).join(", ") || "Revisar"}
                    </span>
                  ) : (
                    <span className="text-muted-foreground/30 text-xs font-bold select-none">—</span>
                  )}
                </td>
                <td className="px-4 py-3 text-right">
                  <Link
                    href={`/servicio-tecnico/agente-cierre/${inc.NroIncidente}?tecnico=${tecnico}&estado=${estado}&top=${top}`}
                    className={`inline-flex h-8 items-center justify-center rounded-xl px-4 font-black text-[10px] uppercase tracking-widest text-white transition-all ${
                      inc.analizado
                        ? "bg-neutral-800 hover:bg-neutral-700 border border-neutral-700"
                        : "bg-orange-500 hover:bg-orange-600 shadow-md shadow-orange-500/20 hover:shadow-lg"
                    }`}
                  >
                    {inc.analizado ? "Ver análisis" : "Analizar"}
                  </Link>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
