# Guía de Uso de Ollama Local (Home GPU) en la PC Laboral

Esta guía explica cómo ejecutar, conectar y optimizar el modelo de Inteligencia Artificial `qwen2.5-coder-gpu:14b` corriendo en la GPU de tu PC hogareña (`RX 7800 XT`) desde tu entorno de desarrollo laboral.

---

## 🌐 Información de Red y Conectividad

* **Dirección IP de casa (Tailscale VPN):** `100.85.12.14`
* **Puerto de Ollama:** `11434`
* **Acceso SSH (sin contraseña):** `ivan@100.85.12.14`

> [!NOTE]
> Para saltear el proxy corporativo del trabajo, se configuró la variable de entorno del sistema `NO_PROXY` incluyendo la IP `100.85.12.14`.

---

## 🚀 Cómo Iniciar Ollama en tu PC Hogareña

Normalmente, Ollama se iniciará de forma automática cuando enciendas tu PC hogareña. Sin embargo, si se cierra o no responde, puedes **iniciarlo de forma remota** desde la terminal de tu PC laboral ejecutando el siguiente comando:

```bash
ssh ivan@100.85.12.14 "C:\Users\Ivan\start_ollama_gpu.bat"
```

Este comando ejecuta un script batch en tu casa que realiza lo siguiente:
1. Cierra cualquier proceso previo de Ollama colgado.
2. Establece la variable `HSA_OVERRIDE_GFX_VERSION=11.0.0` (necesaria para que reconozca tu placa RX 7800 XT).
3. Establece `OLLAMA_HOST=0.0.0.0` (para que acepte conexiones desde el trabajo).
4. Ejecuta Ollama de forma persistente en segundo plano dentro de tu sesión gráfica habitual.

---

## 🛠️ Configuración de Extensiones en tu IDE

### 1. Extensión: Continue (Recomendado para Chat y Autocompletado)

El archivo de configuración de Continue se encuentra en `C:\Users\imartinez.CDSA\.continue\config.yaml`. Ya está configurado de la siguiente manera:

* **Para el Chat (14B Inteligente):** Usa el modelo `qwen2.5-coder-gpu:14b` (VRAM optimizada a 8k de contexto).
* **Para Autocompletado (1.5B Instantáneo):** Usa el modelo `qwen2.5-coder:1.5b` para darte sugerencias en gris en milisegundos mientras escribes.

Para usarlo, ve al panel de **Continue** en la barra lateral izquierda y asegúrate de seleccionar **`Qwen 2.5 Coder (Home GPU)`** en el selector inferior.

### 2. Extensión: Cline (Modo Agente / Planificador)

El archivo de configuración de Cline se encuentra en `C:\Users\imartinez.CDSA\AppData\Roaming\Antigravity IDE\User\globalStorage\saoudrizwan.claude-dev\settings\cline_settings.json`.

* **Model ID:** `qwen2.5-coder-gpu:14b`
* **Model Context Window:** `8192`

*Nota: Se recomienda usar Cline en el modo **Plan** (seleccionable abajo a la derecha) para chatear tradicionalmente y evitar fallos por las herramientas estrictas que Cline intenta inyectar en modo Act.*

