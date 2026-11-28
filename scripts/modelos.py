"""Lista modelos de OpenRouter con salida estructurada, ordenados por precio.

    python -m scripts.modelos [filtro]
"""
import sys

import httpx

datos = httpx.get("https://openrouter.ai/api/v1/models", timeout=30).json()["data"]
filtro = sys.argv[1] if len(sys.argv) > 1 else ""
filas = []
for m in datos:
    if "structured_outputs" in m.get("supported_parameters", []) and filtro in m["id"]:
        p = m["pricing"]
        entrada, salida = float(p["prompt"]) * 1e6, float(p["completion"]) * 1e6
        if entrada >= 0:
            filas.append((entrada, salida, m["id"]))
print(f"{'USD/M entrada':>14} {'USD/M salida':>13}  modelo")
for e, s, i in sorted(filas):
    print(f"{e:14.3f} {s:13.3f}  {i}")
