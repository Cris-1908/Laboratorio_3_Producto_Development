"""Verificador determinista de productos.

Evita que el modelo "adivine": si las palabras del cliente son compatibles con varios
productos, el resultado es ambiguo aunque el modelo haya elegido uno.
"""
from rapidfuzz import fuzz, process

from app.datos import Datos
from app.texto import tokens

# Palabras que no identifican un producto.
VACIAS = {
    "de", "del", "la", "el", "lo", "los", "las", "un", "una", "uno", "unos", "unas", "y", "con",
    "por", "para", "favor", "porfa", "ml", "g", "l", "litro", "medio",
    "fardo", "fardito", "caja", "cajita", "display", "unidad", "botella", "botellita",
    "lata", "latita", "bolsa", "bolsita", "docena",
}
UMBRAL_TYPO = 84


class Catalogo:
    def __init__(self, datos: Datos):
        self.datos = datos
        self.indice: dict[str, set[str]] = {s: set() for s in datos.productos}
        for sku, p in datos.productos.items():
            self.indice[sku].update(tokens(p.nombre))
        for sku, alias in datos.alias:
            if sku in self.indice:
                self.indice[sku].update(tokens(alias))
        for sku in self.indice:
            self.indice[sku] -= VACIAS
        self.vocabulario = sorted(set().union(*self.indice.values()))

    def palabra(self, t: str) -> str | None:
        """Palabra del catálogo equivalente (tolera faltas de ortografía)."""
        if t in self.vocabulario:
            return t
        if t[0].isdigit() or len(t) < 4:
            return None
        hallado = process.extractOne(t, self.vocabulario, scorer=fuzz.ratio, score_cutoff=UMBRAL_TYPO)
        return hallado[0] if hallado else None

    def buscar(self, descripcion: str) -> list[str]:
        """SKUs compatibles con TODAS las palabras. Lista vacía = no se puede afirmar nada."""
        consulta = []
        for t in tokens(descripcion):
            if t in VACIAS:
                continue
            p = self.palabra(t)
            if p is None:
                return []  # palabra desconocida: decide el modelo
            consulta.append(p)
        if not any(not c[0].isdigit() and c != "lb" for c in consulta):
            return []
        return sorted(s for s, voc in self.indice.items() if set(consulta) <= voc)

    def resolver(self, descripcion: str, propuestos: list[str], verificar: bool = True) -> list[str]:
        propuestos = sorted({s for s in propuestos if s in self.datos.productos})  # nunca inventar
        if not verificar:
            return propuestos
        return self.buscar(descripcion) or propuestos
