export function PageShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="absolute inset-0 flex flex-col bg-background text-foreground overflow-hidden font-sans">
      <div className="relative z-10 h-full flex flex-col">
        {children}
      </div>
    </div>
  )
}
