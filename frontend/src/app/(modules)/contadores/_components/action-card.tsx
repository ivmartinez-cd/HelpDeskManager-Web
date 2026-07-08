import { memo, type ElementType, type KeyboardEvent } from "react"
import { ArrowRight } from "lucide-react"
import { Card } from "@/components/ui/card"

interface ActionCardProps {
  icon: ElementType
  title: string
  desc: string
  color: string
  onClick: () => void
}

export const ActionCard = memo(function ActionCard({ icon: Icon, title, desc, color, onClick }: ActionCardProps) {
  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault()
      onClick()
    }
  }

  return (
    <Card
      onClick={onClick}
      onKeyDown={handleKeyDown}
      role="button"
      tabIndex={0}
      className="group cursor-pointer transition-colors hover:border-accent/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-background"
    >
      <div className="p-4">
        <div className={`mb-2 p-2 inline-flex rounded-lg bg-orange-500/10 ${color}`}>
          <Icon className="h-4 w-4" />
        </div>
        <h3 className="text-base font-bold mb-0.5 text-foreground transition-colors group-hover:text-orange-500">{title}</h3>
        <p className="text-muted-foreground text-[11px] leading-tight mb-3 line-clamp-2">{desc}</p>
        <div className="flex items-center gap-2 text-[9px] font-bold text-orange-500">
          INICIAR PROCESO
          <ArrowRight className="h-3 w-3 transition-transform group-hover:translate-x-1" />
        </div>
      </div>
    </Card>
  )
})
