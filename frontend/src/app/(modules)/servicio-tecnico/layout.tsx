import { Metadata } from "next"

export const metadata: Metadata = {
  title: "Servicio Técnico",
  description: "Herramientas de servicio técnico de campo (impresoras/fotocopiadoras).",
}

export default function ServicioTecnicoLayout({ children }: { children: React.ReactNode }) {
  return <>{children}</>
}
