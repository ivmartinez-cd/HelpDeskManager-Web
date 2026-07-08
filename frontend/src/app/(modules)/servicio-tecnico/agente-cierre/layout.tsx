import { Metadata } from "next"

export const metadata: Metadata = {
  title: "Agente de cierre",
  description: "Auditoría de incidentes de servicio técnico antes de habilitar su cierre.",
}

export default function AgenteCierreLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>
}
