"""Lo ÚNICO que se le pide al modelo: entender qué dijo el cliente. Sin precios ni cálculos."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accion: Literal["agregar", "corregir", "quitar"] = Field(description="Operación pedida")
    texto: str = Field(description="Fragmento literal del mensaje que nombra el producto")
    producto: str = Field(description="Cómo nombró el producto, incluida la presentación, sin cantidad ni empaque")
    cantidad: float | None = Field(description="Número dicho por el cliente; null si no dijo")
    unidad: str | None = Field(description="Palabra de unidad usada (fardo, caja, botellas, docena...); null si no dijo")
    skus_candidatos: list[str] = Field(description="Todos los SKU compatibles; vacío si no se vende")


class Extraccion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contiene_pedido: bool
    pide_habitual: bool = Field(description="Pide lo de siempre, lo mismo de la otra vez o similar")
    items: list[Item]
