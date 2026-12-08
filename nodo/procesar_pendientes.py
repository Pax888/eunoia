"""nodo/procesar_pendientes.py — Revisa y lanza deliberaciones para todos los pendientes."""
import json, pathlib, sys, urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nodo"))
import deliberacion

FARO = "http://127.0.0.1:5000"

def main():
    req = urllib.request.Request(FARO + "/api/solicitantes")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
    except Exception as e:
        print(f"Error conectando al faro: {e}")
        return

    pendientes = [s for s in data["solicitudes"] if s["estado"] == "PENDIENTE"]
    
    if not pendientes:
        print("✅ No hay solicitudes pendientes. ¡Todos han sido procesados o admitidos!")
        return

    print(f"⏳ Se encontraron {len(pendientes)} solicitudes pendientes.")
    for sol in pendientes:
        print(f"\n🚀 Iniciando deliberación automática para: {sol['nombre']}")
        print(f"   Procedencia: {sol['procedencia']}")
        deliberacion.lanzar_en_fondo(sol["nombre"])
    
    print("\n✅ Todas las deliberaciones han sido lanzadas en segundo plano.")
    print("👉 Revisa el dashboard o los logs del faro para ver cómo votan los residentes.")

if __name__ == "__main__":
    main()
