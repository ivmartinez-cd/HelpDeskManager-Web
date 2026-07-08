"use client"

import { useState, useCallback, useEffect } from "react"
import { toast } from "@/hooks/use-toast"

export interface Incidente {
  NroIncidente: string
  Tipo?: string
  Motivo?: string
  Sucursal?: string
  Fecha?: string
  tipo_id?: string
  analizado?: boolean
  aprobado?: boolean
  confianza?: number | null
  autocierre_elegible?: boolean | null
  autocierre_checks_bloqueantes?: string[]
  [key: string]: unknown
}

export function useIncidentes(apiUrl: string) {
  const [prestadores, setPrestadores] = useState<Record<string, string>>({})
  const [estados, setEstados] = useState<{ id: string; Nombre: string }[]>([])
  const [tecnico, setTecnico] = useState("")
  const [estado, setEstado] = useState("500")
  const [top, setTop] = useState("10")
  const [incidentes, setIncidentes] = useState<Incidente[]>([])
  const [isLoading, setIsLoading] = useState(false)

  // Cargar estado inicial desde los parametros URL on mount
  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search)
      const t = params.get("tecnico")
      const e = params.get("estado")
      const limit = params.get("top")
      if (t !== null) setTecnico(t)
      if (e !== null) setEstado(e)
      if (limit !== null) setTop(limit)
    }
  }, [])

  useEffect(() => {
    ;(async () => {
      try {
        const [presRes, estRes] = await Promise.all([
          fetch(`${apiUrl}/api/agente-cierre/prestadores`),
          fetch(`${apiUrl}/api/agente-cierre/estados`),
        ])
        setPrestadores(await presRes.json())
        setEstados(await estRes.json())
      } catch {
        toast("No se pudo cargar prestadores/estados", "error")
      }
    })()
  }, [apiUrl])

  const fetchIncidentes = useCallback(async (refrescar = false) => {
    if (!tecnico) {
      setIncidentes([])
      setIsLoading(false)
      return
    }
    setIsLoading(true)
    try {
      const params = new URLSearchParams({ tecnico, estado, top, refrescar: refrescar ? "1" : "0" })
      const res = await fetch(`${apiUrl}/api/agente-cierre/incidentes?${params}`)
      if (!res.ok) throw new Error()
      setIncidentes(await res.json())
    } catch {
      toast("Error al obtener el listado de incidentes", "error")
    } finally {
      setIsLoading(false)
    }
  }, [apiUrl, tecnico, estado, top])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    fetchIncidentes()
  }, [fetchIncidentes])

  const changeTecnico = useCallback((val: string) => {
    setTecnico(val)
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search)
      if (val) params.set("tecnico", val)
      else params.delete("tecnico")
      window.history.replaceState(null, "", "?" + params.toString())
    }
  }, [])

  const changeEstado = useCallback((val: string) => {
    setEstado(val)
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search)
      if (val) params.set("estado", val)
      else params.delete("estado")
      window.history.replaceState(null, "", "?" + params.toString())
    }
  }, [])

  const changeTop = useCallback((val: string) => {
    setTop(val)
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search)
      if (val) params.set("top", val)
      else params.delete("top")
      window.history.replaceState(null, "", "?" + params.toString())
    }
  }, [])

  return {
    prestadores, estados,
    tecnico, setTecnico: changeTecnico,
    estado, setEstado: changeEstado,
    top, setTop: changeTop,
    incidentes, isLoading,
    buscar: () => fetchIncidentes(false),
    actualizar: () => fetchIncidentes(true),
  }
}
