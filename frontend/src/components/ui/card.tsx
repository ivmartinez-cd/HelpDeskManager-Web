import { type HTMLAttributes } from "react"
import { cn } from "@/lib/utils"

export function Card({ className, children, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-2xl border border-black/5 dark:border-white/10 bg-card shadow-sm",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  )
}
