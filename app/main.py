"""API FastAPI."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import ajustes
from app.datos import cargar
from app.esquemas import Respuesta, Solicitud
from app.modelo import ErrorModelo
from app.observabilidad import Observabilidad
from app.servicio import ClienteNoExiste, Servicio

log = logging.getLogger("api")


@asynccontextmanager
async def ciclo(app: FastAPI):
    cfg = ajustes()
    obs = Observabilidad(cfg.mlflow_tracking_uri, cfg.mlflow_experimento)
    obs.iniciar()
    app.state.obs, app.state.servicio, app.state.error = obs, None, None
    try:
        app.state.servicio = Servicio(cfg, cargar(cfg.datos_dir), obs)
    except Exception as e:  # la API arranca y /health explica el motivo
        log.error("Servicio no disponible: %s", e)
        app.state.error = str(e)
    yield
    obs.detener()


app = FastAPI(title="NovaDistribuidora · Pedidos", version="1.0.0", lifespan=ciclo)


@app.exception_handler(RequestValidationError)
async def invalida(_: Request, e: RequestValidationError):
    errores = [f"{'.'.join(str(p) for p in x['loc'][1:]) or 'cuerpo'}: {x['msg']}" for x in e.errors()]
    return JSONResponse(status_code=422, content={"detail": "Solicitud inválida. " + "; ".join(errores)})


@app.post("/v1/pedidos/interpretar", response_model=Respuesta)
def interpretar(solicitud: Solicitud, request: Request):
    servicio = request.app.state.servicio
    if servicio is None:
        raise HTTPException(503, f"Servicio no disponible: {request.app.state.error}")
    try:
        return servicio.interpretar(solicitud)[0]
    except ClienteNoExiste as e:
        raise HTTPException(404, str(e))
    except ErrorModelo as e:
        log.error("Modelo: %s", e)
        raise HTTPException(503, "El modelo de lenguaje no está disponible; intente de nuevo.")


@app.get("/health")
def health(request: Request):
    motivos = []
    if request.app.state.servicio is None:
        motivos.append(request.app.state.error or "servicio no inicializado")
    if not request.app.state.obs.revisar():
        motivos.append("MLflow no está disponible")
    if motivos:
        return {"estado": "degradado", "motivo": "; ".join(motivos)}
    return {"estado": "ok"}
