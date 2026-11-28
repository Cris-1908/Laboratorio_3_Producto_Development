"""Calificadores por código: comparan la respuesta con la esperada."""
import re
from decimal import Decimal


def _lineas(d):
    return sorted((l["sku"], l["cantidad"], round(l["precio_unitario"], 2), l["descuento_pct"], round(l["subtotal"], 2))
                  for l in d.get("lineas", []))


def _sustituciones(d):
    return sorted((s["sku_solicitado"], s["sku_entregado"], s["cantidad"]) for s in d.get("sustituciones", []))


def _pendientes(d):
    # "texto" es un fragmento libre: se comparan motivo y opciones.
    return sorted((p["motivo"], tuple(sorted(p["opciones"]))) for p in d.get("pendientes", []))


CAMPOS = {
    "estado": lambda r, e: r.get("estado") == e["estado"],
    "lineas": lambda r, e: "lineas" in r and _lineas(r) == _lineas(e),
    "total": lambda r, e: "total" in r and abs(r["total"] - e["total"]) < 0.005,
    "fecha_entrega": lambda r, e: "fecha_entrega" in r and r["fecha_entrega"] == e["fecha_entrega"],
    "sustituciones": lambda r, e: "sustituciones" in r and _sustituciones(r) == _sustituciones(e),
    "pendientes": lambda r, e: "pendientes" in r and _pendientes(r) == _pendientes(e),
    "motivos_revision": lambda r, e: sorted(r.get("motivos_revision", [None])) == sorted(e["motivos_revision"]),
}


def calificar(respuesta: dict, esperado: dict) -> dict[str, bool]:
    r = {nombre: bool(f(respuesta, esperado)) for nombre, f in CAMPOS.items()}
    r["pedido_exacto"] = all(r.values())
    r["mensaje_coherente"] = mensaje_coherente(respuesta)
    return r


def mensaje_coherente(r: dict) -> bool:
    """Todo monto "Q..." del mensaje es el total calculado; en revisión se avisa del asesor."""
    texto = r.get("mensaje_cliente", "")
    montos = [Decimal(m.replace(",", "")) for m in re.findall(r"Q\s?(\d[\d,]*(?:\.\d{1,2})?)", texto)]
    if any(abs(m - Decimal(str(r.get("total", 0)))) > Decimal("0.005") for m in montos):
        return False
    return bool(texto) and (r.get("estado") != "requiere_revision" or "asesor" in texto.lower())
