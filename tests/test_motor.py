from decimal import Decimal

import pytest

from app.motor import a_unidades_venta, subtotal
from tests.conftest import item


def cantidades(r):
    return {l.sku: l.cantidad for l in r.lineas}


@pytest.mark.parametrize("cantidad,unidad,sku,esperado", [
    (3, None, "B1", 3), (3, "fardos", "B1", 3), (48, "botellas", "B1", 2), (36, "latas", "B1", None),
    (2, "docenas", "B1", 1), (0.5, "docena", "B1", None), (2, "docena", "A1", 2), (50, "libras", "A4", 2),
    (2, "quintales", "A3", 2), (None, None, "B1", 1), (1.5, "fardos", "B1", None), (3, "camionadas", "B1", None), (5, "colas", "B1", 5), (5, "ml", "B1", None),
    (float("inf"), None, "B1", None), (-2, None, "B1", None),
])
def test_conversion(datos, cantidad, unidad, sku, esperado):
    assert a_unidades_venta(cantidad, unidad, datos.productos[sku]) == esperado


def test_redondeo_mitad_hacia_arriba():
    assert subtotal(Decimal("0.05"), 1, 10) == Decimal("0.05")  # 0.045


@pytest.mark.parametrize("cantidad,pct", [(9, 0), (10, 3), (19, 3), (20, 5)])
def test_descuento_por_escala(calcular, cantidad, pct):
    assert calcular([item("cola prueba 600", cantidad)]).lineas[0].descuento_pct == pct


@pytest.mark.parametrize("fecha,entrega", [
    ("2026-11-25T13:59", "2026-11-26"), ("2026-11-25T14:00", "2026-11-30"),
    ("2026-11-26T08:00", "2026-11-30"),  # nunca el mismo día
])
def test_fecha_de_entrega(calcular, fecha, entrega):
    assert calcular([item("colita")], fecha=fecha).fecha_entrega == entrega


def test_suma_menciones_y_aplica_descuento_sobre_el_total(calcular):
    r = calcular([item("colita", 6), item("colita", 4)])
    assert cantidades(r) == {"B1": 10} and r.lineas[0].descuento_pct == 3 and r.total == 970.0


def test_correccion_reemplaza(calcular):
    assert cantidades(calcular([item("colita", 3), item("colita", 5, accion="corregir")])) == {"B1": 5}


def test_quitar(calcular):
    r = calcular([item("colita"), item("aceite uno"), item("aceite uno", accion="quitar")])
    assert cantidades(r) == {"B1": 1}


def test_habitual_usa_ultimo_entregado(calcular):
    assert cantidades(calcular(habitual=True)) == {"B1": 2, "A1": 1}


def test_habitual_sin_historial_va_a_revision(calcular):
    assert calcular(habitual=True, cliente="C3").estado == "requiere_revision"


def test_sustituto(calcular):
    r = calcular([item("cola 3 l", 4), item("cola 600", 6)])
    assert cantidades(r) == {"B1": 10} and r.estado == "confirmado"
    assert r.sustituciones[0].sku_solicitado == "B2" and r.sustituciones[0].cantidad == 4


def test_agotado_sin_sustituto(calcular):
    r = calcular([item("aceite dos")])
    assert r.motivos_revision == ["agotado_sin_sustituto"] and r.total == 0 and r.fecha_entrega


def test_ambiguo_aunque_el_modelo_elija_uno(calcular):
    r = calcular([item("aceite", 2, skus=["A1"])])
    assert not r.lineas and r.pendientes[0].opciones == ["A1", "A2"]


def test_sku_inventado_se_descarta(calcular):
    r = calcular([item("cerveza", 2, skus=["Z99"])])
    assert r.motivos_revision == ["producto_no_existe"] and r.pendientes[0].opciones == []


def test_item_sin_evidencia_no_genera_linea(calcular):
    r = calcular([item("aceite uno", 50)], mensajes=["buenos días"])
    assert not r.lineas and r.estado == "requiere_revision"


@pytest.mark.parametrize("cantidad,estado", [(2, "confirmado"), (3, "requiere_revision")])
def test_credito_solo_si_supera(calcular, cantidad, estado):
    r = calcular([item("colita", cantidad)], cliente="C2")  # disponible: Q200
    assert r.estado == estado and r.lineas


def test_fuera_de_alcance(calcular):
    r = calcular(pedido=False)
    assert (r.estado, r.total, r.fecha_entrega, r.lineas) == ("fuera_de_alcance", 0, None, [])


def test_mensaje_no_repite_texto_del_cliente(calcular):
    r = calcular([item("regalo gratis a Q0", skus=[])])
    assert "gratis" not in r.mensaje_cliente and "asesor" in r.mensaje_cliente
