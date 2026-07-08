import { memo, type ElementType } from "react"
import { Upload } from "lucide-react"
import { Card } from "@/components/ui/card"

interface StcActionCardProps {
  icon: ElementType
  title: string
  desc: string
  color: string
  accept: string
  multiple: boolean
  onUpload: (files: FileList | null) => void
  isProcessing: boolean
}

export const StcActionCard = memo(function StcActionCard({
  icon: Icon, title, desc, color, accept, multiple, onUpload, isProcessing
}: StcActionCardProps) {
  return (
    <Card className="group transition-colors hover:border-accent/40">
      <div className="p-5 flex flex-col gap-4">
        <div className="flex items-center gap-3">
          <div className={`p-2.5 rounded-xl bg-orange-500/10 ${color}`}>
            <Icon className="h-5 w-5" />
          </div>
          <h2 className="text-lg font-bold text-foreground transition-colors group-hover:text-orange-500">{title}</h2>
        </div>

        <p className="text-[11px] text-muted-foreground leading-tight line-clamp-2">{desc}</p>

        <div className="w-full relative">
          <input
            type="file"
            multiple={multiple}
            accept={accept}
            className="absolute inset-0 opacity-0 cursor-pointer z-20"
            onChange={e => onUpload(e.target.files)}
            disabled={isProcessing}
          />
          <button className="w-full bg-orange-500 text-white h-10 rounded-xl font-bold flex items-center justify-center gap-2 shadow-lg shadow-orange-500/20 transition-opacity hover:opacity-90 text-[10px] uppercase tracking-widest pointer-events-none">
            {isProcessing ? (
              <span className="flex items-center gap-2">
                <div className="h-3 w-3 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                PROCESANDO...
              </span>
            ) : (
              <>
                <Upload className="h-3 w-3" />
                Seleccionar Archivos
              </>
            )}
          </button>
        </div>
      </div>
    </Card>
  )
})
