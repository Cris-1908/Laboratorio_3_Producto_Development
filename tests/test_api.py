import time

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Ajustes
from app.extraccion import Extraccion
from app.modelo import ErrorModelo, Uso
from app.servicio import Servicio
from tests.conftest import item

URL = "/v1/pedidos/interpretar"
VALIDA = {"cliente_id": "C1", "fecha_hora": "2026-11-23T15:20", "mensajes": ["2 colita"]}


class Falso:
    error = False

    def extraer(self, mensajes):
        if self.error:
            raise ErrorModelo("caído")
        return Extraccion(contiene_pedido=True, pide_habitual=False, items=[item("colita", 2)]), Uso("falso")


@pytest.fixture
def api(monkeypatch, datos):
    # MLflow apunta a un puerto cerrado: simula que no está disponible.
    cfg = Ajustes(_env_file=None, mlflow_tracking_uri="http://127.0.0.1:1")
    falso = Falso()
    monkeypatch.setattr(main, "ajustes", lambda: cfg)
    monkeypatch.setattr(main, "cargar", lambda _: datos)
    monkeypatch.setattr(main, "Servicio", lambda c, d, o: Servicio(c, d, o, extractor=falso))
    with TestClient(main.app) as c:
        c.falso = falso
        yield c


def test_contrato(api):
    r = api.post(URL, json=VALIDA)
    assert r.status_code == 200
    assert set(r.json()) == {"cliente_id", "estado", "lineas", "total", "fecha_entrega", "sustituciones",
                             "pendientes", "motivos_revision", "mensaje_cliente"}
    assert r.json()["total"] == 200.0 and r.json()["fecha_entrega"] == "2026-11-26"


def test_cliente_inexistente(api):
    assert api.post(URL, json={**VALIDA, "cliente_id": "C999"}).status_code == 404


@pytest.mark.parametrize("cambio", [
    {"mensajes": []}, {"mensajes": ["  "]}, {"mensajes": "hola"}, {"fecha_hora": "23/11/2026"},
    {"fecha_hora": "2026-02-30T10:00"}, {"fecha_hora": "2026-11-23T15:20:00"}, {"cliente_id": ""},
])
def test_solicitud_invalida(api, cambio):
    r = api.post(URL, json={**VALIDA, **cambio})
    assert r.status_code == 422 and r.json()["detail"]


@pytest.mark.parametrize("campo", ["cliente_id", "fecha_hora", "mensajes"])
def test_campo_faltante(api, campo):
    assert api.post(URL, json={k: v for k, v in VALIDA.items() if k != campo}).status_code == 422


def test_json_mal_formado(api):
    assert api.post(URL, content="{", headers={"content-type": "application/json"}).status_code == 422


def test_sin_mlflow_responde_y_health_lo_refleja(api):
    inicio = time.perf_counter()
    assert api.post(URL, json=VALIDA).status_code == 200
    assert time.perf_counter() - inicio < 2
    h = api.get("/health")
    assert h.status_code == 200 and h.json()["estado"] == "degradado" and "MLflow" in h.json()["motivo"]


def test_health_ok(api, monkeypatch):
    monkeypatch.setattr(main.app.state.obs, "revisar", lambda: True)
    assert api.get("/health").json() == {"estado": "ok"}


def test_modelo_caido(api):
    api.falso.error = True
    assert api.post(URL, json=VALIDA).status_code == 503
