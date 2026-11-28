"""Datos sintéticos y extractor falso: las pruebas no usan el modelo ni los archivos del GES."""
from datetime import datetime

import pandas as pd
import pytest

from app.catalogo import Catalogo
from app.datos import construir
from app.extraccion import Extraccion, Item
from app.motor import Motor


@pytest.fixture(scope="session")
def datos():
    columnas = ["sku", "nombre", "categoria", "presentacion", "unidad_venta", "unidades_por_empaque", "precio", "disponible", "sustituto_sku"]
    productos = pd.DataFrame([
        ["B1", "Cola Prueba 600 ml", "bebidas", "600 ml", "fardo", 24, 100.0, True, None],
        ["B2", "Cola Prueba 3 L", "bebidas", "3 L", "fardo", 6, 90.0, False, "B1"],
        ["A1", "Aceite Uno 750 ml", "abarrotes", "750 ml", "caja", 12, 33.35, True, None],
        ["A2", "Aceite Dos 750 ml", "abarrotes", "750 ml", "caja", 12, 40.0, False, None],
        ["A3", "Arroz Prueba quintal", "abarrotes", "100 lb", "quintal", 1, 400.0, True, None],
        ["A4", "Arroz Prueba 1 lb", "abarrotes", "1 lb", "fardo", 25, 120.0, True, None],
    ], columns=columnas)
    sinonimos = pd.DataFrame([["B1", "colita"], ["A4", "arroz de libra"]], columns=["sku", "alias"])
    escalas = pd.DataFrame([["bebidas", 10, 3], ["bebidas", 20, 5], ["abarrotes", 5, 2]],
                           columns=["categoria", "cantidad_minima", "descuento_pct"])
    clientes = pd.DataFrame([["C1", "lunes,jueves", 5000, 0], ["C2", "sábado", 1000, 800], ["C3", "miércoles", 1000, 0]],
                            columns=["cliente_id", "dias_visita", "limite_credito", "saldo_pendiente"])
    historial = pd.DataFrame([
        ["P1", "C1", "2026-11-01", "A4", 9, "entregado"],
        ["P2", "C1", "2026-11-05", "B1", 2, "entregado"],
        ["P2", "C1", "2026-11-05", "A1", 1, "entregado"],
        ["P3", "C1", "2026-11-09", "A3", 7, "cancelado"],
    ], columns=["pedido_id", "cliente_id", "fecha_entrega", "sku", "cantidad", "estado"])
    historial["fecha_entrega"] = pd.to_datetime(historial["fecha_entrega"])
    return construir(productos, sinonimos, escalas, clientes, historial)


def item(producto, cantidad=1, skus=(), accion="agregar", unidad=None, texto=None):
    return Item(accion=accion, texto=texto or producto, producto=producto, cantidad=cantidad,
                unidad=unidad, skus_candidatos=list(skus))


@pytest.fixture
def calcular(datos):
    motor = Motor(Catalogo(datos))

    def _(items=(), habitual=False, cliente="C1", fecha="2026-11-23T09:00", mensajes=None, pedido=True):
        ex = Extraccion(contiene_pedido=pedido, pide_habitual=habitual, items=list(items))
        mensajes = mensajes or [" ".join(i.texto for i in items) or "mensaje"]
        return motor.calcular(datos.clientes[cliente], datetime.fromisoformat(fecha), mensajes, ex)

    return _
