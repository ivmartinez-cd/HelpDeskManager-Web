import { Collapsible } from "@/components/ui/collapsible"

interface RecorteCollapsibleProps {
  summary: string
  descripcion: string
  imagenes: string[]
}

/** Muestra uno o mas recortes PNG (base64) de la planilla, para que el
 * operador revise a ojo un dato que el check correspondiente no confirmo. */
export function RecorteCollapsible({ summary, descripcion, imagenes }: RecorteCollapsibleProps) {
  if (imagenes.length === 0) return null
  return (
    <Collapsible summary={summary}>
      <p className="text-xs text-muted-foreground mb-3">{descripcion}</p>
      <div className="flex flex-col gap-4">
        {imagenes.map((b64, i) => (
          <div key={i}>
            {imagenes.length > 1 && (
              <p className="text-xs text-muted-foreground mb-1">Página {i + 2} del PDF:</p>
            )}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={`data:image/png;base64,${b64}`}
              alt={summary}
              className="w-full rounded-xl border border-black/5 dark:border-white/10"
            />
          </div>
        ))}
      </div>
    </Collapsible>
  )
}
