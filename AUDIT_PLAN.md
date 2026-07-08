# Plan de Auditoría y Optimización de HelpDesk Manager Web

Este documento recopila las optimizaciones identificadas en el backend (FastAPI) y frontend (Next.js) del proyecto para mejorar la estabilidad ante cargas concurrentes, evitar colisiones de archivos temporales, asegurar la compatibilidad en Docker y proteger el consumo de recursos e IA.

---

## 🔍 Hallazgos y Mejoras Identificadas

### 1. Backend (FastAPI)

*   **🔒 Colisión de Archivos Temporales (Riesgo en Concurrencia)**: 
    *   *Problema*: Endpoints como `process_ftp_client`, `stc_process_db3`, `tool_en0`, `tool_suma_fija` y `tool_proyeccion` escriben archivos temporales directamente en la carpeta raíz `uploads/` usando nombres fijos o basados en el original. Al terminar, la limpieza en el bloque `finally` borra destructivamente todos los archivos `*.db3*`, lo cual corromperá ejecuciones paralelas de otros usuarios concurrentes.
    *   *Solución*: Implementar aislamiento por `session_id` (UUID) creando subcarpetas dedicadas para cada petición (igual que se hace en `/api/contadores/process-db3`).

*   **🐍 Ejecución de Intérprete Python en Subprocesos**:
    *   *Problema*: En `ers_api.py`, la recarga automática del token de Epson se invoca mediante `subprocess.run(["python", "-m", "services.ers_token_refresher"])`. En contenedores Docker Linux (donde el binario suele llamarse `python3`), esta llamada fallará con un error de comando no encontrado.
    *   *Solución*: Reemplazar el comando hardcodeado por `sys.executable` para que llame exactamente al mismo intérprete que está ejecutando la app.

*   **🧵 Control de Hilos y Tareas en Segundo Plano**:
    *   *Problema*: El módulo de `agente_cierre.py` inicia procesos de auditoría pesados en segundo plano usando `threading.Thread(..., daemon=True).start()`. Esto no tiene límite de hilos (susceptible a denegación de servicio si se presiona el botón repetidamente) y dificulta el cierre y manejo limpio de sesiones de base de datos (`db.close()`).
    *   *Solución*: Migrar la ejecución en segundo plano a `BackgroundTasks` nativas de FastAPI para un manejo controlado y seguro de recursos.

*   **🔑 Credenciales por Defecto en el Repositorio**:
    *   *Problema*: Las credenciales de acceso a Epson ERS (`insumos@canaldirecto.com.ar`, `C@nal3160`) y URLs de bases de datos están hardcodeadas como valores fallback en los scripts.
    *   *Solución*: Eliminar los valores de fallback. La aplicación debe validar en su arranque (`startup`) que las variables de entorno requeridas en el `.env` estén presentes y lanzar un error controlado si faltan.

*   **⏳ Límite preventivo de Páginas en IA de Visión**:
    *   *Problema*: Al auditar un incidente, se envía el PDF completo codificado en Base64 a Claude 3.5 Sonnet de Anthropic. Si un usuario sube por error un PDF masivo (ej. 50 páginas), se consumirá una enorme cantidad de tokens de entrada.
    *   *Solución*: Usar `fitz` (PyMuPDF) para analizar el PDF antes de mandarlo a la IA. Si tiene más de 6 páginas, lanzar un error controlado para evitar costes innecesarios.

---

## 🛠️ Plan de Modificaciones Propuestas

### Módulo: Backend (FastAPI)

1.  **[main.py](file:///c:/Users/imartinez.CDSA/Desktop/Proyectos/HelpDeskManager-Web/backend/main.py)**:
    *   Refactorizar los endpoints de procesamiento de archivos para utilizar aislamiento por UUID en la carpeta de subida y limpieza.
2.  **[ers_api.py](file:///c:/Users/imartinez.CDSA/Desktop/Proyectos/HelpDeskManager-Web/backend/services/ers_api.py)**:
    *   Usar `sys.executable` para la auto-renovación del token de ERS.
3.  **[ers_token_refresher.py](file:///c:/Users/imartinez.CDSA/Desktop/Proyectos/HelpDeskManager-Web/backend/services/ers_token_refresher.py)**:
    *   Remover credenciales fallback. Validar variables de entorno `EPSON_ERS_USERNAME` y `EPSON_ERS_PASSWORD`.
4.  **[agente_cierre.py](file:///c:/Users/imartinez.CDSA/Desktop/Proyectos/HelpDeskManager-Web/backend/routers/agente_cierre.py)**:
    *   Reemplazar hilos de `threading.Thread` por `BackgroundTasks` de FastAPI.
5.  **[vision_extract.py](file:///c:/Users/imartinez.CDSA/Desktop/Proyectos/HelpDeskManager-Web/backend/services/agente_cierre/vision_extract.py)**:
    *   Añadir control del número máximo de páginas en el PDF antes de llamar al API de Anthropic.

---

## 🏁 Plan de Verificación

*   **Pruebas Concurrentes**: Simular peticiones simultáneas de procesamiento de archivos en el frontend y validar que no haya interferencias entre ellas.
*   **Prueba de Renovación ERS**: Forzar expiración de token y validar su renovación automática sin fallos en Docker.
*   **Prueba de PDF Masivo**: Subir un PDF largo a la auditoría del Agente de Cierre y confirmar que sea rechazado preventivamente con un mensaje claro.
