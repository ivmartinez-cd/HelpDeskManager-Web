"use client"

import { useState, type ReactNode } from "react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { Calculator, ExternalLink, Link as LinkIcon, Wrench, Menu, ArrowLeft, LayoutGrid, LogOut } from "lucide-react"
import { ModeToggle } from "@/components/mode-toggle"
import { NotificationBell } from "@/components/notification-bell"
import { cn } from "@/lib/utils"

interface NavItem {
  href: string
  label: string
  icon: typeof Calculator
}

const navItems: NavItem[] = [
  { href: "/contadores", label: "Contadores", icon: Calculator },
  { href: "/stc", label: "STC", icon: ExternalLink },
  { href: "/recursos", label: "Recursos", icon: LinkIcon },
  { href: "/servicio-tecnico", label: "Servicio Técnico", icon: Wrench },
]

export function Sidebar({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  const [mobileOpen, setMobileOpen] = useState(false)

  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`)

  return (
    <div className="flex h-full w-full">
      {/* Sidebar corporativo, siempre oscuro */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 -translate-x-full transform flex-col bg-[#18181b] border-r border-white/5 transition-transform lg:translate-x-0",
          mobileOpen && "translate-x-0",
        )}
      >
        <div className="flex h-16 items-center gap-3 border-b border-white/10 px-5">
          <svg className="h-6 w-6 shrink-0 fill-current text-accent" viewBox="0 0 1080 1080" xmlns="http://www.w3.org/2000/svg">
            <path d="m829.66,237.17l29.97,9.1c-33.52,8.21-285.25,325.2-5.55,603.13l58.6,46.39c-86.57-26.64-235.75-57.49-339.63-294.93-16-36.56-88.57-285.77,117.43-483.48,44.17,58.96,72.23,88.45,139.18,119.79Z"/>
            <path d="m445.85,433.08l21.57-27.5c-.04,125.94,15.82,206.11,114.51,330.16,126.09,158.5,323.43,172.87,323.43,172.87-228.42,21.98-357.97-80.86-381.14-93.94-18.87-10.66-187.58-114-256.67-323.11,120.04,29.63,153.33-30.97,178.31-58.48Z"/>
            <path d="m271.29,722.43l1.2-39.07c76.36,75.92,117.1,124.1,243.74,183.8,93.23,43.95,206.89,71.92,382.25,58.16-136.17,52.48-332.95,40.14-412.25,19.98-21-5.34-146.7-23.09-318.91-148.11,95.4-5.06,100.72-64.11,103.97-74.76Z"/>
          </svg>
          <span className="truncate text-xs font-black uppercase tracking-widest text-white">
            HelpDesk<span className="text-accent">Manager</span>
          </span>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto thin-scrollbar p-3">
          {navItems.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={cn(
                "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
                isActive(item.href)
                  ? "bg-accent text-accent-foreground shadow-md shadow-accent/30"
                  : "text-white/60 hover:bg-white/8 hover:text-white",
              )}
            >
              <item.icon className="h-4.5 w-4.5 shrink-0" />
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="border-t border-white/10 p-3">
          <Link
            href="/"
            className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-white/60 transition-colors hover:bg-white/8 hover:text-white"
          >
            <ArrowLeft className="h-4.5 w-4.5 shrink-0" />
            Volver al inicio
          </Link>
        </div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setMobileOpen(false)} />
      )}

      {/* Contenido del modulo */}
      <div className="flex flex-1 flex-col overflow-hidden lg:pl-64">
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center justify-between border-b border-border bg-card/90 px-4 backdrop-blur lg:px-6">
          <button
            className="rounded-lg p-2 hover:bg-muted lg:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label="Abrir menú"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex-1" />
          <div className="flex items-center gap-2.5">
            <a
              href="http://localhost:5173/portal"
              className="mr-1.5 flex items-center gap-1.5 rounded-xl border border-border bg-card px-3.5 py-1.5 text-xs font-bold text-muted-foreground hover:bg-muted hover:text-foreground transition-all duration-150 shadow-sm"
              title="Cambiar de módulo"
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Cambiar módulo</span>
            </a>
            <NotificationBell />
            <ModeToggle />
            <div className="ml-2.5 flex items-center gap-2 border-l border-border pl-3.5">
              <div className="hidden text-right sm:block">
                <p className="text-xs font-black leading-none text-foreground uppercase tracking-tight">Administrador</p>
                <p className="text-[9px] font-bold text-muted-foreground uppercase tracking-widest mt-0.5">Administrador</p>
              </div>
              <a
                href="http://localhost:5173/portal"
                className="rounded-xl p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-all duration-150"
                title="Cerrar sesión"
              >
                <LogOut className="h-4 w-4" />
              </a>
            </div>
          </div>
        </header>

        <div className="relative flex-1 overflow-y-auto thin-scrollbar">{children}</div>
      </div>
    </div>
  )
}
