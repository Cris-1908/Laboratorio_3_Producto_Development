"""Evaluación reproducible en MLflow y comparación de configuraciones.

    python -m evaluacion.evaluar                          # todas las configuraciones
    python -m evaluacion.evaluar --solo gpt41mini_v2      # una o varias
    python -m evaluacion.evaluar --limite 5               # prueba rápida y barata
"""
import argparse
import json
import os
import statistics
import time
from dataclasses import asdict
from pathlib import Path

os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "1")  # latencias comparables
os.environ.setdefault("MLFLOW_GENAI_EVAL_SKIP_TRACE_VALIDATION", "true")  # no gastar una llamada extra

import mlflow
import pandas as pd
from mlflow.entities import Feedback
from mlflow.genai.scorers import scorer

from app.config import Ajustes
from app.datos import cargar
from app.esquemas import Solicitud
from app.observabilidad import Observabilidad
from app.servicio import Servicio
from evaluacion.metricas import CAMPOS, calificar

NOMBRES = [*CAMPOS, "pedido_exacto", "mensaje_coherente"]


@scorer
def pedido(outputs, expectations):
    return [Feedback(name=k, value=v) for k, v in calificar(outputs, expectations["respuesta"]).items()]


def leer_casos(rutas):
    casos = []
    for ruta in rutas:
        casos += [json.loads(l) for l in Path(ruta).read_text(encoding="utf-8").splitlines() if l.strip()]
    return casos


def percentil(valores, q):
    v = sorted(valores)
    return v[min(len(v) - 1, round(q * (len(v) - 1)))]


def evaluar(conf: dict, casos: list, datos, salida: Path) -> dict:
    nombre = conf["nombre"]
    cfg = Ajustes(**{k: v for k, v in conf.items() if k != "nombre"}, openrouter_fallback_model="")
    obs = Observabilidad("", cfg.mlflow_experimento)
    obs.disponible = True
    servicio = Servicio(cfg, datos, obs)
    por_clave = {json.dumps(c["entrada"], sort_keys=True, ensure_ascii=False): c for c in casos}
    registro: dict[str, dict] = {}

    def predecir(cliente_id, fecha_hora, mensajes):
        entrada = {"cliente_id": cliente_id, "fecha_hora": fecha_hora, "mensajes": list(mensajes)}
        caso = por_clave[json.dumps(entrada, sort_keys=True, ensure_ascii=False)]
        time.sleep(float(os.getenv("EVAL_PAUSA_S", "0")))
        inicio = time.perf_counter()
        uso = None
        try:
            respuesta, uso = servicio.interpretar(Solicitud(**entrada))
            salida_ = respuesta.model_dump()
        except Exception as e:  # un fallo cuenta como error, no detiene la evaluación
            salida_ = {"error": f"{type(e).__name__}: {e}"}
        registro[caso["id"]] = {
            "latencia_s": time.perf_counter() - inicio, "respuesta": salida_,
            "uso": asdict(uso) if uso else {},
        }
        return salida_

    tabla = [{"inputs": c["entrada"], "expectations": {"respuesta": c["esperado"]}} for c in casos]
    with mlflow.start_run(run_name=nombre) as run:
        mlflow.log_params({
            "extractor": cfg.extractor,
            "modelo": cfg.openrouter_model if cfg.extractor == "llm" else "ninguno",
            "prompt_version": cfg.prompt_version if cfg.extractor == "llm" else "n/a",
            "verificador_catalogo": cfg.verificador_catalogo, "casos": len(casos),
            "razonamiento": cfg.llm_razonamiento or "n/a",
        })
        mlflow.genai.evaluate(data=tabla, predict_fn=predecir, scorers=[pedido])

        filas = []
        for c in casos:
            r = registro[c["id"]]
            filas.append({
                "id": c["id"], "tipo": c["tipo"], **calificar(r["respuesta"], c["esperado"]),
                "latencia_s": round(r["latencia_s"], 3), "costo_usd": r["uso"].get("costo_usd"),
                "tokens_entrada": r["uso"].get("tokens_entrada"), "tokens_salida": r["uso"].get("tokens_salida"),
                "mensajes": " | ".join(c["entrada"]["mensajes"]),
                "respuesta": json.dumps(r["respuesta"], ensure_ascii=False),
                "esperado": json.dumps(c["esperado"], ensure_ascii=False),
            })
        df = pd.DataFrame(filas)
        errores = int(df["respuesta"].str.startswith('{"error"').sum())
        costos = df["costo_usd"].dropna()
        resumen = {
            **{f"acierto_{k}": round(float(df[k].mean()), 4) for k in NOMBRES},
            "latencia_p50_s": round(statistics.median(df["latencia_s"]), 3),
            "latencia_p95_s": round(percentil(df["latencia_s"], 0.95), 3),
            "errores": errores,
        }
        if len(costos):
            resumen["costo_total_usd"] = round(float(costos.sum()), 6)
            resumen["costo_por_1000_usd"] = round(float(costos.mean()) * 1000, 4)
        mlflow.log_metrics(resumen)

        detalle = salida / f"detalle_{nombre}.csv"
        df.to_csv(detalle, index=False)
        por_tipo = df.groupby("tipo")["pedido_exacto"].agg(["mean", "count"])
        por_tipo.to_csv(salida / f"por_tipo_{nombre}.csv")
        mlflow.log_artifact(str(detalle))
        mlflow.log_artifact(str(salida / f"por_tipo_{nombre}.csv"))
        return {"configuracion": nombre, **resumen, "run_id": run.info.run_id}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", nargs="+", default=["data/ejemplos/mensajes_dev.jsonl", "evaluacion/casos_propios.jsonl"])
    ap.add_argument("--configs", default="evaluacion/configuraciones.json")
    ap.add_argument("--solo", nargs="*")
    ap.add_argument("--limite", type=int)
    ap.add_argument("--salida", default="evidencia")
    a = ap.parse_args()

    base = Ajustes()
    mlflow.set_tracking_uri(base.mlflow_tracking_uri or "sqlite:///mlflow_local.db")
    mlflow.set_experiment(base.mlflow_experimento + "-evaluacion")
    casos = leer_casos(a.casos)[: a.limite]
    datos = cargar(base.datos_dir)
    salida = Path(a.salida)
    salida.mkdir(exist_ok=True)

    configs = json.loads(Path(a.configs).read_text())
    if a.solo:
        configs = [c for c in configs if c["nombre"] in a.solo]
    resultados = [evaluar(c, casos, datos, salida) for c in configs]

    ruta = salida / "comparacion.csv"
    nuevo = pd.DataFrame(resultados)
    if ruta.exists():  # conserva corridas de otras configuraciones
        previo = pd.read_csv(ruta)
        nuevo = pd.concat([previo[~previo["configuracion"].isin(nuevo["configuracion"])], nuevo])
    nuevo.to_csv(ruta, index=False)
    columnas = [c for c in ["configuracion", "acierto_pedido_exacto", "acierto_estado", "acierto_lineas",
                            "latencia_p50_s", "latencia_p95_s", "costo_por_1000_usd", "errores"] if c in nuevo]
    md = ["| " + " | ".join(columnas) + " |", "|" + "---|" * len(columnas)]
    md += ["| " + " | ".join(str(f[c]) for c in columnas) + " |" for _, f in nuevo.iterrows()]
    (salida / "comparacion.md").write_text(f"Casos evaluados: {len(casos)}\n\n" + "\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
