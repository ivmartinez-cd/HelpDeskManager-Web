// Ver AUTOCIERRE_REGLAS.md (raíz del repo) para la tabla completa de reglas.
export const BLOQUEOS_LABELS: Record<string, string> = {
  fecha: "Fecha",
  repuesto: "Repuesto",
  contador: "Contador",
  serie: "Nro. de Serie",
}

export const EXCEPCIONES_LABELS: Record<string, string> = {
  fecha_insegura_coincide: "Fecha insegura, pero coincide con el sistema",
  fecha_confusion_1_7: "Fecha no coincide, pero sí corrigiendo una posible confusión de trazo 1/7",
  repuesto_pendiente_autocarga: "Repuesto pendiente de auto-carga",
  red_ausente: "Hoja de red no encontrada (no bloqueante)",
}
