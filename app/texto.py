"""Normalización de texto informal."""
import re
import unicodedata

EQUIVALENCIAS = {"libra": "lb", "libras": "lb", "lbs": "lb", "litros": "litro", "lts": "litro"}


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip()


def singular(p: str) -> str:
    return p[:-1] if len(p) > 3 and p.endswith("s") else p


def tokens(texto: str) -> list[str]:
    t = normalizar(texto)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    t = re.sub(r"litro y medio", "1.5", t)
    salida = []
    for p in re.findall(r"\d+(?:\.\d+)?|[a-zñ]+", t):
        salida.append(singular(EQUIVALENCIAS.get(p, p)))
    return salida
