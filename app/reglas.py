"""Línea base SIN modelo (expresiones regulares). Sirve como alternativa de comparación."""
import re

from app.catalogo import Catalogo
from app.extraccion import Extraccion, Item
from app.texto import normalizar

NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
           "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15,
           "veinte": 20}
UNIDADES = r"(?:fardos?|farditos?|cajas?|cajitas?|displays?|botellas?|latas?|bolsas?|docenas?|paquetes?|unidades|quintales|quintal|libras)"
HABITUAL = r"lo de siempre|pedido de siempre|lo de cada semana|lo mismo (?:de|del|que) [\w ]*?(?:vez|pedido|pasada)"
NUM = r"(\d+|" + "|".join(NUMEROS) + r")"


class ExtractorReglas:
    def __init__(self, catalogo: Catalogo):
        self.catalogo = catalogo

    def extraer(self, mensajes: list[str]):
        from app.modelo import Uso

        t = " . ".join(normalizar(linea) for m in mensajes for linea in m.splitlines() if linea.strip())
        habitual = bool(re.search(HABITUAL, t))
        t = re.sub(HABITUAL, " . ", t)
        t = t.replace("litro y medio", "1.5")
        items: list[Item] = []
        accion = "agregar"
        partes = re.split(r"(?<!\d)[.,;](?!\d)|[.,;](?=\s)|\n| y tambien | tambien | y |(?=\bpero\b)", t)
        for seg in filter(None, (p.strip(" -¿?!") for p in partes)):
            fijada = None
            if re.search(r"\b(sin|quite\w*|quitar)\b", seg):
                accion_seg = "quitar"
                seg = re.sub(r".*\b(sin|quite\w*|quitar)\b:?", " ", seg)
            else:
                if re.search(r"\b(corrijo|mejor|perdon|que sean)\b", seg):
                    accion = "corregir"
                accion_seg = accion
                if accion == "corregir":
                    m = re.search(r"\b(?:son|sean|mejor)\s+" + NUM + r"\b", seg)
                    if m:
                        fijada, seg = m[1], seg[: m.start()] + " " + seg[m.end():]
                    seg = re.sub(r"\b(corrijo|mejor|perdon|ah no|no|que)\b:?", " ", seg)
            item = self._item(seg.strip(" :"), accion_seg, fijada)
            if item is None and fijada and items:  # "no, que sean 6": corrige lo último
                item = items[-1].model_copy(update={"accion": "corregir", "cantidad": float(NUMEROS.get(fijada, fijada)), "unidad": None})
            if item:
                items.append(item)
                accion = "agregar"
        return Extraccion(contiene_pedido=habitual or bool(items), pide_habitual=habitual, items=items), Uso("reglas", costo_usd=0.0)

    def _item(self, seg: str, accion: str, fijada: str | None) -> Item | None:
        cantidad, unidad, original = fijada, None, seg
        m = re.search(r":\s*" + NUM + r"$", seg) or re.search(r"\bx\s*" + NUM + r"$", seg)
        if m:
            cantidad, seg = m[1], seg[: m.start()]
        m = re.search(r"(?<![\d.])\b" + NUM + r"\s+(?:(" + UNIDADES + r")\s+)?(?:de\s+)?(?=[a-z])", seg)
        if m and cantidad is None:
            cantidad, unidad, seg = m[1], m[2], seg[m.end():]
        n = None if cantidad is None else float(NUMEROS.get(cantidad, cantidad))
        palabras = seg.split()
        # El tramo más largo que el catálogo reconoce es el producto.
        for largo in range(len(palabras), 0, -1):
            for i in range(len(palabras) - largo + 1):
                desc = " ".join(palabras[i : i + largo])
                skus = self.catalogo.buscar(desc)
                if skus:
                    return Item(accion=accion, texto=desc, producto=desc, cantidad=n, unidad=unidad, skus_candidatos=skus)
        if n is not None and seg.strip() and accion == "agregar":  # pidió algo que no se vende
            desc = seg.strip()
            return Item(accion=accion, texto=original.strip(), producto=desc, cantidad=n, unidad=unidad, skus_candidatos=[])
        return None
