"""Regresión con los casos publicados usando la línea base (se omite si no están los datos)."""
import json
from pathlib import Path

import pytest

from app.config import Ajustes
from app.datos import cargar
from app.esquemas import Solicitud
from app.observabilidad import Observabilidad
from app.servicio import Servicio
from evaluacion.metricas import calificar

RAIZ = Path(__file__).parent.parent
DEV = RAIZ / "data" / "ejemplos" / "mensajes_dev.jsonl"


@pytest.mark.skipif(not DEV.is_file(), reason="faltan los archivos del GES en data/")
def test_linea_base_no_empeora():
    cfg = Ajustes(_env_file=None, extractor="reglas")
    s = Servicio(cfg, cargar(str(RAIZ / "data")), Observabilidad("", ""))
    casos = [json.loads(l) for l in DEV.read_text(encoding="utf-8").splitlines()]
    aciertos = sum(calificar(s.interpretar(Solicitud(**c["entrada"]))[0].model_dump(), c["esperado"])["pedido_exacto"] for c in casos)
    assert aciertos / len(casos) >= 0.94
