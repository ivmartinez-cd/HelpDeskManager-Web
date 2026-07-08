import os

from dotenv import load_dotenv

load_dotenv()

WSDL_URL = "https://wsg.cdsisa.com.ar/wsAyC_server.php?wsdl"
SOAP_ENDPOINT = "https://wsg.cdsisa.com.ar/wsAyC_server.php"
SOAP_BINDING = "{urn:wsAyC}wsAyCBinding"

WEBAGENTES_BASE = "https://webagentes.canaldirecto.com.ar"
WEBAGENTES_USER = os.environ.get("WEBAGENTES_USER")
WEBAGENTES_PASS = os.environ.get("WEBAGENTES_PASS")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5")

# Precio "intro" vigente hasta 2026-08-31 (ver tabla de precios de Claude API).
# Despues de esa fecha el precio de Sonnet 5 sube a $3.00 / $15.00 -- actualizar aca.
SONNET_PRECIO_ENTRADA_POR_MTOK = float(os.environ.get("SONNET_PRECIO_ENTRADA_POR_MTOK", "2.00"))
SONNET_PRECIO_SALIDA_POR_MTOK = float(os.environ.get("SONNET_PRECIO_SALIDA_POR_MTOK", "10.00"))

# Alternativa a Anthropic (evaluada 2026-07-08 por falta de credito en la cuenta de
# Claude). gemini-2.5-pro es el equivalente de gama alta de Gemini a Sonnet 5 --
# mismo criterio de tool-calling forzado, misma logica de clasificacion/extraccion.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-pro")
GEMINI_PRECIO_ENTRADA_POR_MTOK = float(os.environ.get("GEMINI_PRECIO_ENTRADA_POR_MTOK", "1.25"))
GEMINI_PRECIO_SALIDA_POR_MTOK = float(os.environ.get("GEMINI_PRECIO_SALIDA_POR_MTOK", "10.00"))

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
