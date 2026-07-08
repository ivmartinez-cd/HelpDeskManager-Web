import { type SelectHTMLAttributes } from "react"
import { cn } from "@/lib/utils"

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string
}

export function Select({ label, className, children, ...props }: SelectProps) {
  return (
    <div className="space-y-1.5">
      {label && <label className="text-xs font-bold uppercase tracking-wide text-muted-foreground">{label}</label>}
      <select
        className={cn(
          "w-full rounded-xl border border-black/10 dark:border-white/10 bg-background px-3 py-2 text-sm outline-none transition-colors focus:ring-2 focus:ring-accent/40",
          className,
        )}
        {...props}
      >
        {children}
      </select>
    </div>
  )
}
