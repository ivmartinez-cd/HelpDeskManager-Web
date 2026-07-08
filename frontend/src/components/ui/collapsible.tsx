"use client"

import { useState, type ReactNode } from "react"
import { ChevronDown } from "lucide-react"

interface CollapsibleProps {
  summary: string
  children: ReactNode
  defaultOpen?: boolean
}

/** Seccion plegable simple -- reemplaza el <details>/<summary> HTML que
 * usaba la version Flask del Agente de cierre para mostrar recortes de imagen. */
export function Collapsible({ summary, children, defaultOpen = false }: CollapsibleProps) {
  const [open, setOpen] = useState(defaultOpen)

  return (
    <div className="rounded-2xl border border-black/5 dark:border-white/10 bg-card/30 overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="w-full flex items-center justify-between gap-3 px-5 py-3 text-left font-bold text-sm text-foreground hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
      >
        {summary}
        <ChevronDown className={`h-4 w-4 shrink-0 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && <div className="px-5 pb-5 pt-1 border-t border-black/5 dark:border-white/10">{children}</div>}
    </div>
  )
}
