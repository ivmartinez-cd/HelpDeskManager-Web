"use client"

import { useState, useEffect, useCallback, useRef, type MutableRefObject } from "react"
import { toast } from "@/hooks/use-toast"

export interface Check {
  status: string
  detalle: string
  codigos_pendientes?: string[]
}

export interface Autocierre {
  elegible: boolean | null
  checks_bloqueantes: string[]
  excepciones_aplicadas: string[]
}

export interface ResultadoAuditoria {
  incidente: string
  error?: string
  empresa?: string
  sucursal?: string
  motivo?: string
  tecnico_id?: string
  tecnico_nombre?: string
  tipo_id?: string
  ya_cerrado?: boolean
  check_fecha?: Check
  check_repuesto?: Check
  check_contador?: Check
  check_serie?: Check
  check_red?: Check
  costo_extraccion_usd?: number
  autocierre?: Autocierre | null
  fecha_crop_png_b64?: string | null
  contador_paginas_png_b64?: string[]
  serie_paginas_png_b64?: string[]
}

const POLL_MS = 2000

type PollTimer = ReturnType<typeof setTimeout> | null

/** Poll-ea GET /incidentes/{nro} hasta que "listo" sea true. Es una funcion
 * de modulo (no un hook) para poder recursar por nombre sin problemas de
 * "accessed before declared" con useCallback. */
async function pollHastaListo(
  apiUrl: string,
  nro: string,
  timerRef: MutableRefObject<PollTimer>,
  onListo: (data: ResultadoAuditoria) => void,
) {
  try {
    const res = await fetch(`${apiUrl}/api/agente-cierre/incidentes/${nro}`)
    const data = await res.json()
    if (data.listo) {
      onListo(data)
    } else {
      timerRef.current = setTimeout(() => pollHastaListo(apiUrl, nro, timerRef, onListo), POLL_MS)
    }
  } catch {
    toast("Error de conexión auditando el incidente", "error")
    timerRef.current = setTimeout(() => pollHastaListo(apiUrl, nro, timerRef, onListo), POLL_MS)
  }
}

export function useAuditoria(apiUrl: string, nro: string) {
  const [resultado, setResultado] = useState<ResultadoAuditoria | null>(null)
  const [cargando, setCargando] = useState(true)
  const [accionEnCurso, setAccionEnCurso] = useState(false)
  const pollRef = useRef<PollTimer>(null)

  const onListo = useCallback((data: ResultadoAuditoria) => {
    setResultado(data)
    setCargando(false)
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCargando(true)
    setResultado(null)
    fetch(`${apiUrl}/api/agente-cierre/incidentes/${nro}/auditar`, { method: "POST" })
      .finally(() => pollHastaListo(apiUrl, nro, pollRef, onListo))
    return () => {
      // pollRef.current se lee al momento del cleanup a proposito (no es un
      // nodo DOM): queremos cancelar el timer vigente, que puede haber sido
      // reprogramado por pollHastaListo despues del render.
      // eslint-disable-next-line react-hooks/exhaustive-deps
      if (pollRef.current) clearTimeout(pollRef.current)
    }
  }, [apiUrl, nro, onListo])

  const reauditar = useCallback(async () => {
    setCargando(true)
    setResultado(null)
    await fetch(`${apiUrl}/api/agente-cierre/incidentes/${nro}/reauditar`, { method: "POST" })
    pollHastaListo(apiUrl, nro, pollRef, onListo)
  }, [apiUrl, nro, onListo])

  const cargarRepuesto = useCallback(async (codigo: string) => {
    setAccionEnCurso(true)
    try {
      const res = await fetch(`${apiUrl}/api/agente-cierre/incidentes/${nro}/repuesto`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ codigo }),
      })
      const data = await res.json()
      if (data.status === "OK") {
        toast("Repuesto cargado correctamente", "success")
        setCargando(true)
        setResultado(null)
        pollHastaListo(apiUrl, nro, pollRef, onListo)
      } else {
        toast(`No se pudo cargar el repuesto: ${data.message}`, "error")
      }
    } catch {
      toast("Error de conexión al cargar el repuesto", "error")
    } finally {
      setAccionEnCurso(false)
    }
  }, [apiUrl, nro, onListo])

  const cerrar = useCallback(async (observaciones: string) => {
    setAccionEnCurso(true)
    try {
      const res = await fetch(`${apiUrl}/api/agente-cierre/incidentes/${nro}/cerrar`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ observaciones }),
      })
      const data = await res.json()
      if (data.status === "OK") {
        toast("Incidente cerrado correctamente", "success")
        setResultado(prev => (prev ? { ...prev, ya_cerrado: true } : prev))
        return true
      }
      toast(`No se pudo cerrar: ${data.message}`, "error")
      return false
    } catch {
      toast("Error de conexión al cerrar el incidente", "error")
      return false
    } finally {
      setAccionEnCurso(false)
    }
  }, [apiUrl, nro])

  return { resultado, cargando, accionEnCurso, reauditar, cargarRepuesto, cerrar }
}
