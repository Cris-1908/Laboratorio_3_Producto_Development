"""Carga de los archivos publicados por el equipo docente."""
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pandas as pd

from app.texto import normalizar

DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]


@dataclass(frozen=True)
class Producto:
    sku: str
    nombre: str
    categoria: str
    presentacion: str
    unidad_venta: str
    unidades_por_empaque: int
    precio: Decimal
    disponible: bool
    sustituto_sku: str | None


@dataclass(frozen=True)
class Cliente:
    cliente_id: str
    dias_visita: frozenset[int]  # 0 = lunes
    limite_credito: Decimal
    saldo_pendiente: Decimal


@dataclass
class Datos:
    productos: dict[str, Producto]
    alias: list[tuple[str, str]]                       # (sku, alias)
    escalas: dict[str, list[tuple[int, int]]]          # categoria -> [(minimo, pct)]
    clientes: dict[str, Cliente]
    habituales: dict[str, list[tuple[str, int]]]       # cliente -> último pedido entregado


def construir(productos, sinonimos, escalas, clientes, historial) -> Datos:
    prods = {}
    for r in productos.to_dict("records"):
        sust = r.get("sustituto_sku")
        prods[r["sku"]] = Producto(
            sku=r["sku"], nombre=r["nombre"], categoria=r["categoria"],
            presentacion=r["presentacion"], unidad_venta=r["unidad_venta"],
            unidades_por_empaque=int(r["unidades_por_empaque"]),
            precio=Decimal(str(r["precio"])), disponible=bool(r["disponible"]),
            sustituto_sku=None if pd.isna(sust) or not sust else str(sust),
        )

    esc: dict[str, list[tuple[int, int]]] = {}
    for r in escalas.to_dict("records"):
        esc.setdefault(r["categoria"], []).append((int(r["cantidad_minima"]), int(r["descuento_pct"])))

    clis = {}
    for r in clientes.to_dict("records"):
        dias = frozenset(DIAS.index(normalizar(d)) for d in r["dias_visita"].split(",") if d.strip())
        clis[r["cliente_id"]] = Cliente(
            r["cliente_id"], dias,
            Decimal(str(r["limite_credito"])), Decimal(str(r["saldo_pendiente"])),
        )

    habituales: dict[str, list[tuple[str, int]]] = {}
    entregados = historial[historial["estado"] == "entregado"]
    for cid, grupo in entregados.groupby("cliente_id"):
        ultimo = grupo.sort_values(["fecha_entrega", "pedido_id"]).iloc[-1]["pedido_id"]
        filas = grupo[grupo["pedido_id"] == ultimo]
        habituales[cid] = [(s, int(c)) for s, c in zip(filas["sku"], filas["cantidad"])]

    return Datos(prods, [(r["sku"], r["alias"]) for r in sinonimos.to_dict("records")],
                 esc, clis, habituales)


def cargar(directorio: str) -> Datos:
    """Acepta <dir>/datos/*.parquet (estructura del ZIP) o <dir>/*.parquet."""
    base = Path(directorio)
    if (base / "datos").is_dir():
        base = base / "datos"
    nombres = ["productos", "sinonimos", "precios_escala", "clientes", "historial_pedidos"]
    faltan = [n for n in nombres if not (base / f"{n}.parquet").is_file()]
    if faltan:
        raise FileNotFoundError(f"Faltan archivos en {base}: {', '.join(faltan)}")
    return construir(*(pd.read_parquet(base / f"{n}.parquet") for n in nombres))
