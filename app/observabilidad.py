"""MLflow opcional: la API nunca espera ni falla por él.

Un hilo revisa la disponibilidad; si MLflow cae, se dejan de crear trazas.
"""
import logging
import os
import threading
from contextlib import contextmanager

import httpx

os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "3")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
os.environ.setdefault("MLFLOW_ENABLE_ASYNC_TRACE_LOGGING", "true")

import mlflow  # noqa: E402

log = logging.getLogger("observabilidad")


class _Nulo:
    def set_inputs(self, *_): ...
    def set_outputs(self, *_): ...
    def set_attributes(self, *_): ...


class Observabilidad:
    def __init__(self, uri: str, experimento: str, intervalo: float = 5.0):
        self.uri, self.experimento, self.intervalo = uri.rstrip("/"), experimento, intervalo
        self.disponible = False
        self._fin = threading.Event()

    def iniciar(self) -> None:
        if self.uri:
            threading.Thread(target=self._vigilar, daemon=True).start()

    def detener(self) -> None:
        self._fin.set()

    def revisar(self) -> bool:
        """Comprobación rápida (máx. ~1 s) usada por /health y por el hilo."""
        if not self.uri:
            return False
        try:
            ok = httpx.get(f"{self.uri}/health", timeout=1.0, trust_env=False).status_code == 200
        except httpx.HTTPError:
            ok = False
        if not ok:
            self.disponible = False
        return ok

    def _vigilar(self) -> None:
        while not self._fin.is_set():
            if self.revisar() and not self.disponible:
                try:
                    mlflow.set_tracking_uri(self.uri)
                    mlflow.set_experiment(self.experimento)
                    self.disponible = True
                except Exception as e:  # pragma: no cover
                    log.warning("MLflow no inicializado: %s", e)
            self._fin.wait(self.intervalo)

    @contextmanager
    def span(self, nombre: str, tipo: str = "CHAIN"):
        cm = actual = None
        if self.disponible:
            try:
                cm = mlflow.start_span(name=nombre, span_type=tipo)
                actual = cm.__enter__()
            except Exception as e:  # pragma: no cover
                log.warning("Sin traza: %s", e)
                cm = None
        try:
            yield actual or _Nulo()
        except BaseException as e:
            if cm:
                _cerrar(cm, e)
                cm = None
            raise
        finally:
            if cm:
                _cerrar(cm, None)


def _cerrar(cm, error) -> None:
    try:
        cm.__exit__(type(error) if error else None, error, error.__traceback__ if error else None)
    except Exception as e:  # el error original lo propaga quien llama
        if e is not error:
            log.warning("No se pudo cerrar la traza: %s", e)
