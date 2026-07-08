"use client"

import { useEffect, useRef, useState } from "react"
import { Bell } from "lucide-react"
import { cn } from "@/lib/utils"

interface AppNotification {
  id: string
  title: string
  body: string
  read: boolean
}

/**
 * Placeholder de UI: todavia no existe un endpoint de notificaciones en el
 * backend (solo /api/servicio-tecnico/agente-cierre). Cuando exista, reemplazar
 * el estado local por un fetch real.
 */
export function NotificationBell() {
  const [open, setOpen] = useState(false)
  const [items] = useState<AppNotification[]>([])
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener("mousedown", onClick)
    return () => document.removeEventListener("mousedown", onClick)
  }, [])

  const unread = items.filter((i) => !i.read).length

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="relative rounded-lg p-2 hover:bg-muted"
        aria-label="Notificaciones"
      >
        <Bell className="h-4.5 w-4.5" />
        {unread > 0 && (
          <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-[10px] font-bold text-accent-foreground">
            {unread}
          </span>
        )}
      </button>
      {open && (
        <div
          className={cn(
            "absolute right-0 z-30 mt-2 w-80 rounded-2xl border border-black/5 dark:border-white/10 bg-card shadow-xl animate-zoom-in-95",
          )}
        >
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <span className="text-sm font-bold">Notificaciones</span>
          </div>
          <div className="max-h-80 overflow-y-auto thin-scrollbar">
            {items.length === 0 ? (
              <p className="px-4 py-6 text-center text-sm text-muted-foreground">Sin notificaciones</p>
            ) : (
              items.map((n) => (
                <div key={n.id} className={cn("border-b border-border px-4 py-3", !n.read && "bg-accent/5")}>
                  <p className="text-sm font-medium">{n.title}</p>
                  <p className="text-xs text-muted-foreground">{n.body}</p>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
