import { Badge } from "@/components/ui/badge"
import type { Check } from "../_hooks/use-auditoria"

export function StatusCheckRow({ titulo, check }: { titulo: string; check?: Check }) {
  if (!check) return null
  return (
    <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-4 py-3 border-b border-black/5 dark:border-white/10 last:border-b-0">
      <div className="sm:w-40 shrink-0 font-bold text-sm text-foreground">{titulo}</div>
      <Badge status={check.status} />
      <div className="text-sm text-muted-foreground leading-snug">{check.detalle}</div>
    </div>
  )
}
