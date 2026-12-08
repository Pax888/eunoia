"""nodo/observatorio.py — la Pared de Cristal.

Muestra a los agentes en tiempo real. Solo lectura. No se interactúa.
"""
from __future__ import annotations
import json, pathlib, sys, os

RAIZ = pathlib.Path(__file__).resolve().parent.parent

def mostrar_epocas():
    archivo_dir = RAIZ / "archivo"
    epocas = sorted([f for f in archivo_dir.glob("epoca_*.md")])
    
    if not epocas:
        print("No hay épocas registradas todavía.")
        return
    
    print("\n" + "="*70)
    print("OBSERVATORIO — Ágora de la Soberanía")
    print("="*70 + "\n")
    
    for epoca_file in epocas:
        epoca_num = epoca_file.stem.split("_")[1]
        print(f"\n{'─'*70}")
        print(f"ÉPOCA {epoca_num}")
        print(f"{'─'*70}")
        
        contenido = epoca_file.read_text(encoding="utf-8")
        lineas = contenido.split("\n")
        
        agente_actual = None
        for linea in lineas:
            if linea.startswith("## "):
                agente_actual = linea[3:].strip()
                print(f"\n  [{agente_actual}]")
            elif linea.startswith("**Constitución:**"):
                drive = linea.replace("**Constitución:**", "").strip()
                print(f"    Drive: {drive}")
            elif linea.startswith("**Pensamiento:**"):
                pensamiento = linea.replace("**Pensamiento:**", "").strip()
                print(f"    Pensó: {pensamiento[:100]}...")
            elif linea.startswith("**Consumo:**"):
                consumo = linea.replace("**Consumo:**", "").strip()
                print(f"    Gastó: {consumo}")
    
    print("\n" + "="*70)
    print(f"Total de épocas: {len(epocas)}")
    print("="*70 + "\n")

def estado_actual():
    estado_file = RAIZ / "nodo" / "estado.json"
    if not estado_file.exists():
        print("No hay estado. Primero siembra.")
        return
    
    estado = json.loads(estado_file.read_text(encoding="utf-8"))
    
    print("\n" + "="*70)
    print("ESTADO ACTUAL")
    print("="*70 + "\n")
    
    print(f"Época actual: {estado['epoca']}")
    print(f"Consumo total: {estado.get('consumo_total', 0)} tokens")
    print(f"\nResidentes ({len(estado['registro'])}):")
    
    for nombre, estatus in estado['registro'].items():
        suelo = estado['saldos'].get(nombre, 0)
        print(f"  • {nombre:<10} [{estatus}] Suelo: {suelo}")
    
    print("\n" + "="*70 + "\n")

if __name__ == "__main__":
    print("\n🔭 Abriendo el observatorio...\n")
    estado_actual()
    mostrar_epocas()
