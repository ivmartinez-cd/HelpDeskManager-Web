import sys
import json
import database
import models
import routers.agente_cierre as r

def main():
    if len(sys.argv) < 2:
        print("Uso: python test_auditoria.py <nro_incidente> [anthropic|gemini]")
        sys.exit(1)

    nro = sys.argv[1].strip()
    proveedor = (sys.argv[2].strip().lower() if len(sys.argv) > 2 else "anthropic")
    if proveedor not in ("anthropic", "gemini"):
        print("Proveedor invalido, usar 'anthropic' o 'gemini'")
        sys.exit(1)

    if proveedor == "gemini":
        import services.agente_cierre.gemini_extract as vision_mod
    else:
        import services.agente_cierre.vision_extract as vision_mod

    print(f"=== INICIANDO AUDITORIA LOCAL DE INCIDENTE {nro} (proveedor: {proveedor}) ===")

    # 1. Limpiar cache previa en DB
    db = database.SessionLocal()
    db.query(models.AgenteCierreAuditoria).filter(
        models.AgenteCierreAuditoria.nro_incidente == nro
    ).delete()
    db.commit()
    print("[1/3] Cache de auditoria previa eliminada de la base de datos.")

    # 2. Ejecutar auditoria sincronica
    print(f"[2/3] Enviando adjuntos a {proveedor} para analisis y extraccion...")
    try:
        resultado = r.auditar_incidente(
            nro,
            r._get_soap(),
            r._get_web(),
            vision_mod.extract_planilla_data,
            vision_mod=vision_mod,
        )
    except Exception as e:
        print(f"ERROR ejecutando la auditoria: {e}")
        sys.exit(1)
        
    # 3. Mostrar resultados formateados
    print("\n=== [3/3] RESULTADOS DE LA AUDITORIA ===")
    print(f"Prestador/Tecnico: {resultado.get('tecnico_nombre')}")
    print(f"Articulo/Motivo: {resultado.get('motivo')}")
    print(f"Costo extraccion IA: USD {resultado.get('costo_extraccion_usd', 0.0):.4f}")
    
    print("\n--- DATOS EXTRAIDOS POR LA IA ---")
    planilla = resultado.get("_planilla_extraida", {})
    for k, v in planilla.items():
        if not k.startswith("_"):
            print(f"  {k}: {v}")
            
    print("\n--- ESTADOS DE LOS CHECKS ---")
    checks = ["check_fecha", "check_repuesto", "check_contador", "check_serie", "check_red"]
    for c in checks:
        chk = resultado.get(c, {})
        print(f"  {c.upper():<15}: [{chk.get('status')}] - {chk.get('detalle')}")
        
    print("\n--- DATOS DE CORTES / RECORTE DE IMAGEN ---")
    print(f"  Recorte de fecha: {'Si (PNG generado)' if resultado.get('_fecha_crop_png') else 'No'}")
    print(f"  Paginas de config/contador renderizadas: {len(resultado.get('_contador_paginas_png') or [])} paginas")
    print(f"  Paginas de serie renderizadas: {len(resultado.get('_serie_paginas_png') or [])} paginas")
    
    print("========================================")

if __name__ == "__main__":
    main()
