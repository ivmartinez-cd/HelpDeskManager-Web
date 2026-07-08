import { type ReactNode } from "react"

interface PageHeaderProps {
  title: ReactNode
  description?: string
  action?: ReactNode
}

export function PageHeader({ title, description, action }: PageHeaderProps) {
  return (
    <div className="flex flex-col gap-4 shrink-0 md:flex-row md:items-end md:justify-between">
      <div>
        <h1 className="text-2xl font-bold sm:text-3xl">{title}</h1>
        {description && <p className="mt-1 text-muted-foreground">{description}</p>}
      </div>
      {action && <div className="flex gap-3">{action}</div>}
    </div>
  )
}
