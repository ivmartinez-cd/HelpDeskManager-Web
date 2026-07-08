"use client"

import Link from "next/link"
import { ClipboardCheck, ArrowRight } from "lucide-react"
import { PageShell } from "@/components/ui/page-shell"
import { PageHeader } from "@/components/ui/page-header"
import { Card } from "@/components/ui/card"

function SubModuleCard({
  href,
  icon: Icon,
  title,
  description,
}: {
  href: string
  icon: React.ElementType
  title: string
  description: string
}) {
  return (
    <Link href={href} className="block h-full">
      <Card className="group h-full p-6 transition-colors hover:border-accent/40">
        <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-xl bg-orange-500/10 text-orange-500">
          <Icon className="h-5 w-5" />
        </div>
        <h3 className="mb-2 text-xl font-bold text-foreground transition-colors group-hover:text-orange-500">
          {title}
        </h3>
        <p className="mb-6 text-[13px] leading-snug text-muted-foreground">{description}</p>
        <div className="inline-flex items-center gap-2 text-xs font-bold text-orange-500 transition-colors group-hover:text-orange-400">
          Abrir
          <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
        </div>
      </Card>
    </Link>
  )
}

export default function ServicioTecnicoPage() {
  return (
    <PageShell>
      <div className="h-full overflow-y-auto custom-scrollbar flex flex-col px-4">
        <div className="m-auto w-full max-w-[1600px] flex flex-col gap-6 py-6">
          <PageHeader
            title="Servicio Técnico"
            description="Herramientas para el equipo de servicio técnico de impresoras/fotocopiadoras."
          />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 md:gap-10 w-full max-w-3xl">
            <SubModuleCard
              href="/servicio-tecnico/agente-cierre"
              icon={ClipboardCheck}
              title="Agente de cierre"
              description="Audita un incidente contra la planilla de servicio técnico (fecha, repuesto, contador, serie, red) antes de habilitar su cierre."
            />
          </div>
        </div>
      </div>
    </PageShell>
  )
}
