"""Contrato HTTP (Anexo del laboratorio)."""
import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

MotivoPendiente = Literal[
    "producto_ambiguo", "producto_no_existe", "agotado_sin_sustituto", "cantidad_no_convertible"
]
Motivo = Literal[
    "producto_ambiguo", "producto_no_existe", "agotado_sin_sustituto",
    "cantidad_no_convertible", "credito_excedido",
]
Estado = Literal["confirmado", "requiere_revision", "fuera_de_alcance"]

FORMATO_FECHA_HORA = "%Y-%m-%dT%H:%M"
MAX_MENSAJES = 50
MAX_CARACTERES = 2000


class Solicitud(BaseModel):
    cliente_id: str = Field(min_length=1, max_length=20)
    fecha_hora: str
    mensajes: list[str] = Field(min_length=1, max_length=MAX_MENSAJES)

    @field_validator("fecha_hora")
    @classmethod
    def _fecha(cls, v: str) -> str:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", v):
            raise ValueError("fecha_hora debe usar el formato AAAA-MM-DDTHH:MM")
        datetime.strptime(v, FORMATO_FECHA_HORA)  # rechaza fechas inexistentes
        return v

    @field_validator("mensajes")
    @classmethod
    def _mensajes(cls, v: list[str]) -> list[str]:
        if any(not m.strip() for m in v):
            raise ValueError("los mensajes no pueden estar vacíos")
        if any(len(m) > MAX_CARACTERES for m in v):
            raise ValueError(f"cada mensaje admite hasta {MAX_CARACTERES} caracteres")
        return v

    @property
    def recibido(self) -> datetime:
        return datetime.strptime(self.fecha_hora, FORMATO_FECHA_HORA)


class Linea(BaseModel):
    sku: str
    cantidad: int = Field(gt=0)
    precio_unitario: float
    descuento_pct: int
    subtotal: float


class Sustitucion(BaseModel):
    sku_solicitado: str
    sku_entregado: str
    cantidad: int


class Pendiente(BaseModel):
    motivo: MotivoPendiente
    texto: str
    opciones: list[str]


class Respuesta(BaseModel):
    cliente_id: str
    estado: Estado
    lineas: list[Linea]
    total: float
    fecha_entrega: str | None
    sustituciones: list[Sustitucion]
    pendientes: list[Pendiente]
    motivos_revision: list[Motivo]
    mensaje_cliente: str
