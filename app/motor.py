"""Políticas de negocio (politicas.md). Código puro y determinista: el modelo no calcula nada."""
import re
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from rapidfuzz import fuzz

from app.catalogo import Catalogo
from app.datos import Cliente, Producto
from app.esquemas import Linea, Pendiente, Respuesta, Sustitucion
from app.extraccion import Extraccion, Item
from app.mensaje import redactar
from app.texto import normalizar, singular, tokens

HORA_CORTE = 14
CENTAVO = Decimal("0.01")
EMPAQUES = {"fardo", "fardito", "caja", "cajita", "display"}
SUELTAS = {"unidad", "unidade", "botella", "botellita", "lata", "latita", "bolsa", "bolsita",
           "sobre", "sobrecito", "barra", "barrita", "paquete", "paquetito", "pomo", "bote", "tubo"}
UMBRAL_EVIDENCIA = 60
CANTIDAD_MAXIMA = 100_000  # descarta cifras absurdas


def a_unidades_venta(cantidad: float | None, unidad: str | None, p: Producto) -> int | None:
    """Unidades de venta, o None si la conversión no es exacta."""
    n = Decimal(1) if cantidad is None else Decimal(str(cantidad))
    u = singular(normalizar(unidad).split()[-1]) if unidad and unidad.strip() else ""
    if not (n.is_finite() and 0 < n <= CANTIDAD_MAXIMA):
        return None
    upe = Decimal(p.unidades_por_empaque)
    medida = re.match(r"([\d.]+) (lb|rollos)", p.presentacion)

    if not u or u in EMPAQUES or u == singular(p.unidad_venta) or (p.unidad_venta == "quintal" and u == "quintale"):
        r = n
    elif u == "docena":
        r = n * 12 / upe
    elif u in SUELTAS:
        r = n / upe
    elif u in {"lb", "libra"} and medida and medida[2] == "lb":
        por_unidad = Decimal(medida[1])
        # quintal: la presentación ya es el empaque completo (100 lb).
        r = n / por_unidad / upe
    elif u == "rollo" and medida and medida[2] == "rollos":
        r = n / Decimal(medida[1]) / upe
    elif u not in {"ml", "g", "l"} and {u, u.removesuffix("e")} & set(tokens(p.nombre)):
        r = n  # el modelo tomó como unidad una palabra del nombre
    else:
        return None
    return int(r) if r > 0 and r == r.to_integral_value() else None


def fecha_entrega(recibido: datetime, cliente: Cliente) -> date:
    efectiva = recibido.date() + timedelta(days=1 if recibido.hour >= HORA_CORTE else 0)
    for i in range(1, 8):
        d = efectiva + timedelta(days=i)
        if d.weekday() in cliente.dias_visita:
            return d
    raise ValueError(f"El cliente {cliente.cliente_id} no tiene días de visita")


def descuento(escalas: list[tuple[int, int]], cantidad: int) -> int:
    return max((pct for minimo, pct in escalas if cantidad >= minimo), default=0)


def subtotal(precio: Decimal, cantidad: int, pct: int) -> Decimal:
    return (precio * cantidad * (100 - pct) / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)


class Motor:
    def __init__(self, catalogo: Catalogo, verificar: bool = True):
        self.catalogo = catalogo
        self.datos = catalogo.datos
        self.verificar = verificar

    def calcular(self, cliente: Cliente, recibido: datetime, mensajes: list[str], ex: Extraccion) -> Respuesta:
        pedido: dict[str, int] = {}
        pendientes: list[Pendiente] = []
        if ex.contiene_pedido:
            if ex.pide_habitual:
                habitual = self.datos.habituales.get(cliente.cliente_id)
                if habitual:
                    pedido.update(habitual)
                else:
                    pendientes.append(Pendiente(motivo="producto_ambiguo", texto="pedido habitual sin historial", opciones=[]))
            entrada = normalizar(" ".join(mensajes))
            for item in ex.items:
                self._aplicar(item, entrada, pedido, pendientes)

        cantidades: dict[str, int] = {}
        sustituciones: list[Sustitucion] = []
        for sku, cant in pedido.items():
            p = self.datos.productos[sku]
            if not p.disponible:
                s = self.datos.productos.get(p.sustituto_sku or "")
                if s is None or not s.disponible:
                    pendientes.append(Pendiente(motivo="agotado_sin_sustituto", texto=p.nombre, opciones=[sku]))
                    continue
                sustituciones.append(Sustitucion(sku_solicitado=sku, sku_entregado=s.sku, cantidad=cant))
                sku = s.sku
            cantidades[sku] = cantidades.get(sku, 0) + cant

        lineas, total = [], Decimal(0)
        for sku, cant in cantidades.items():
            p = self.datos.productos[sku]
            pct = descuento(self.datos.escalas.get(p.categoria, []), cant)
            st = subtotal(p.precio, cant, pct)
            total += st
            lineas.append(Linea(sku=sku, cantidad=cant, precio_unitario=float(p.precio), descuento_pct=pct, subtotal=float(st)))

        motivos = list(dict.fromkeys(p.motivo for p in pendientes))
        if lineas and cliente.saldo_pendiente + total > cliente.limite_credito:
            motivos.append("credito_excedido")
        if motivos:
            estado = "requiere_revision"
        elif lineas:
            estado = "confirmado"
        else:
            estado = "fuera_de_alcance"
        entrega = None if estado == "fuera_de_alcance" else fecha_entrega(recibido, cliente)

        r = Respuesta(
            cliente_id=cliente.cliente_id, estado=estado, lineas=lineas, total=float(total),
            fecha_entrega=entrega.isoformat() if entrega else None, sustituciones=sustituciones,
            pendientes=pendientes, motivos_revision=motivos, mensaje_cliente="",
        )
        r.mensaje_cliente = redactar(r, recibido, self.datos)
        return r

    def _aplicar(self, item: Item, entrada: str, pedido: dict[str, int], pendientes: list[Pendiente]) -> None:
        texto = item.producto.strip()[:120] or item.texto.strip()[:120]
        skus = self.catalogo.resolver(item.producto, item.skus_candidatos, self.verificar)

        # "2 quintales de arroz": la unidad dicha identifica la presentación.
        if len(skus) > 1 and singular(normalizar(item.unidad or "")) in {"quintal", "quintale"}:
            skus = [s for s in skus if self.datos.productos[s].unidad_venta == "quintal"] or skus

        # Evidencia: lo que el modelo dice haber leído debe estar en los mensajes.
        if fuzz.partial_ratio(normalizar(item.texto), entrada) < UMBRAL_EVIDENCIA:
            pendientes.append(Pendiente(motivo="producto_ambiguo", texto=texto, opciones=skus))
            return

        # Correcciones y exclusiones se refieren a algo ya pedido.
        if item.accion != "agregar":
            presentes = [s for s in skus if s in pedido]
            if len(presentes) == 1:
                skus = presentes
            previos = [p for p in pendientes if set(p.opciones) & set(skus)]
            if item.accion == "quitar":
                if len(skus) == 1 or not presentes:
                    for s in presentes:
                        del pedido[s]
                    for p in previos:
                        pendientes.remove(p)
                else:
                    pendientes.append(Pendiente(motivo="producto_ambiguo", texto=texto, opciones=presentes))
                return
            if len(skus) == 1:
                for p in previos:
                    pendientes.remove(p)

        if not skus:
            pendientes.append(Pendiente(motivo="producto_no_existe", texto=texto, opciones=[]))
            return
        if len(skus) > 1:
            pendientes.append(Pendiente(motivo="producto_ambiguo", texto=texto, opciones=skus))
            return
        sku = skus[0]
        if item.accion == "corregir" and item.cantidad is None:
            return
        n = a_unidades_venta(item.cantidad, item.unidad, self.datos.productos[sku])
        if n is None:
            if item.accion == "corregir":
                pedido.pop(sku, None)
            pendientes.append(Pendiente(motivo="cantidad_no_convertible", texto=item.texto.strip()[:120], opciones=[sku]))
            return
        pedido[sku] = n if item.accion == "corregir" else pedido.get(sku, 0) + n
