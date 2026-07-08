# Reglas para Cierre Automático — Agente de Cierre

Base de reglas para decidir qué incidentes auditados por `auditar_incidente()`
pueden cerrarse automáticamente y cuáles necesitan revisión de un operador.
No es una política única ("todo OK o nada") — cada uno de los 5 checks tiene
su propia regla, con excepciones puntuales acordadas con Ivan.

Estado: **borrador en discusión**, todavía no implementado. Antes de escribir
código se van a validar estas reglas contra incidentes reales.

---

## Tabla de reglas por check

| Check | Estado | ¿Bloquea auto-cierre? | Motivo |
|---|---|---|---|
| Fecha | `OK` | No | Coincide con el sistema |
| Fecha | `N/A` | No | No aplica (app móvil, sin planilla manuscrita) |
| Fecha | `REVISAR` — lecturas inconsistentes entre intentos de la IA | **Sí** | Ni la propia IA logra una lectura estable, no hay nada confiable para comparar |
| Fecha | `REVISAR` — lectura insegura (`fecha_legible=False`) pero el valor leído **coincide** con el sistema | No (con nota) | Ver "Regla de excepción: Fecha insegura" abajo |
| Fecha | `REVISAR` — lectura clara pero **no coincide** con el sistema | **Sí** | Discrepancia real |
| Repuesto | `OK` / `N/A` | No | — |
| Repuesto | `PENDIENTE_CARGA` (código de barras leído, no cargado en el sistema) | No — se auto-carga primero | Se carga el código con el mismo endpoint que ya usa el panel (`/incidentes/{nro}/repuesto`); si la carga da OK, se re-audita y se sigue con el cierre en el mismo ciclo |
| Repuesto | `REVISAR` (tareas mencionan reemplazo, sin código detectado) | **Sí** | No hay dato para auto-cargar, alguien tiene que revisar la planilla |
| Contador | `OK` | No | — |
| Contador | `REVISAR` (cualquier motivo) | **Sí, sin excepciones** | Impacto directo en facturación (páginas impresas) |
| Serie | `OK` | No | — |
| Serie | `REVISAR` (cualquier motivo) | **Sí, sin excepciones** | Impacto en identidad del activo — posible máquina distinta a la registrada |
| Red | `OK` | No | — |
| Red | `REVISAR` (no se encontró hoja de datos de red) | No | Frecuentemente legítimo: el equipo puede estar conectado por USB, o el técnico simplemente se olvidó de adjuntarla — no es obligatoria |

Reverificación (segunda lectura dedicada de la IA cuando la primera dio
REVISAR): si el check termina en `OK` gracias a la reverificación, **cuenta
igual que un OK directo** para el auto-cierre — ya es una segunda pasada
dedicada solo a ese campo.

## Regla de excepción: "Fecha insegura pero coincide"

Hoy `check_fecha()` en `backend/services/agente_cierre/audit.py` devuelve
`REVISAR` apenas `fecha_legible=False`, sin llegar a comparar el valor leído
contra la fecha del sistema. Para aplicar esta excepción hace falta un cambio
de código ahí: cuando `fecha_legible=False` y **no** hay lecturas
inconsistentes entre intentos (`_lecturas_inconsistentes` vacío), igual
parsear el valor leído (`fecha_servicio`) y compararlo contra la fecha del
sistema. Si coincide, es candidato a auto-cierre (con nota de que la lectura
era insegura pero quedó confirmada por coincidencia). El check le sigue
mostrando "insegura" al operador en el panel — el override es solo a nivel
del motor de auto-cierre, no cambia lo que ve un humano revisando a mano.

## Auditoría del override

Cuando el motor auto-cierra pese a que algún check muestra `REVISAR` (por una
excepción activada, ej. fecha insegura-pero-coincide, o red ausente):

1. Se agrega una nota explícita en las observaciones de cierre que van a
   WebAgentes, mencionando qué regla de excepción se aplicó.
2. Se guarda un registro aparte en Postgres (nueva tabla o columna) con qué
   incidentes fueron auto-cerrados y qué regla disparó cada uno — consultable
   después sin depender de WebAgentes.

## Rollout

Arranca en **modo simulado (dry-run)**: el motor evalúa cada incidente
auditado y marca "habría cerrado automáticamente" / "va a revisión" y por
qué, pero no ejecuta ningún cierre real contra WebAgentes. Se revisa un
tiempo así antes de activar cierres reales.

## Pendiente

- Validar esta tabla contra incidentes reales (Ivan va a traer ejemplos
  concretos para revisar caso por caso antes de implementar).
- Definir si hace falta restringir por tipo de incidente (Correctivo /
  Preventivo / Instalación-Desinstalación) o por prestador — no se llegó a
  discutir todavía.
- Diseñar el schema de la tabla/columna de auditoría del override en Postgres.
