"""Confirmación al cliente por plantilla: no puede contradecir el pedido ni repetir texto inyectado."""
from datetime import date, datetime

from app.datos import Datos
from app.esquemas import Respuesta

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def _cantidad(n: int, unidad: str) -> str:
    plural = "" if n == 1 else ("es" if unidad.endswith("l") else "s")
    return f"{n} {unidad}{plural}"


def redactar(r: Respuesta, recibido: datetime, datos: Datos) -> str:
    saludo = "Buenos días" if recibido.hour < 12 else "Buenas tardes" if recibido.hour < 19 else "Buenas noches"
    if r.estado == "fuera_de_alcance":
        return f"¡{saludo}! Gracias por escribirnos. Un asesor atenderá su mensaje. Si desea hacer un pedido, indíquenos productos y cantidades."

    partes = [f"¡{saludo}!"]
    nombre = lambda s: datos.productos[s].nombre
    if r.lineas:
        detalle = ", ".join(f"{_cantidad(l.cantidad, datos.productos[l.sku].unidad_venta)} de {nombre(l.sku)}" for l in r.lineas)
        partes.append(f"Anotamos: {detalle}. Total: Q{r.total:,.2f}.")
    for s in r.sustituciones:
        partes.append(f"{nombre(s.sku_solicitado)} está agotado; en su lugar va {nombre(s.sku_entregado)}.")
    for p in r.pendientes:
        opciones = " o ".join(nombre(s) for s in p.opciones)
        if p.motivo == "agotado_sin_sustituto":
            partes.append(f"{opciones} está agotado y no se incluye.")
        elif p.motivo == "producto_ambiguo" and opciones:
            partes.append(f"Falta precisar un producto: {opciones}.")
        elif p.motivo == "cantidad_no_convertible":
            partes.append(f"La cantidad de {opciones} no completa unidades de venta.")
        elif p.motivo == "producto_no_existe":
            partes.append("Uno de los productos solicitados no está en nuestro catálogo.")
    if r.estado == "requiere_revision":
        partes.append("Un asesor revisará y le confirmará el pedido.")
    if r.fecha_entrega and r.lineas:
        d = date.fromisoformat(r.fecha_entrega)
        prefijo = "Entrega prevista" if r.estado == "requiere_revision" else "Entrega"
        partes.append(f"{prefijo}: {DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}.")
    partes.append("¡Gracias!")
    return " ".join(partes)
