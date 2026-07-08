type BadgeVariant = "ok" | "revisar" | "pendiente_carga" | "na" | "error"

const VARIANT_STYLES: Record<BadgeVariant, string> = {
  ok: "bg-emerald-500/10 text-emerald-500 border-emerald-500/20",
  revisar: "bg-amber-500/10 text-amber-500 border-amber-500/20",
  pendiente_carga: "bg-sky-500/10 text-sky-500 border-sky-500/20",
  na: "bg-muted text-muted-foreground border-transparent",
  error: "bg-destructive/10 text-destructive border-destructive/20",
}

const STATUS_TO_VARIANT: Record<string, BadgeVariant> = {
  OK: "ok",
  REVISAR: "revisar",
  PENDIENTE_CARGA: "pendiente_carga",
  "N/A": "na",
  ERROR: "error",
  SIN_CONFIRMAR: "revisar",
}

interface BadgeProps {
  status: string
  className?: string
}

/** Pill de estado generico, para usar con cualquier status tipo OK/REVISAR/etc. */
export function Badge({ status, className = "" }: BadgeProps) {
  const variant = STATUS_TO_VARIANT[status] ?? "na"
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-bold uppercase tracking-wide ${VARIANT_STYLES[variant]} ${className}`}
    >
      {status}
    </span>
  )
}
