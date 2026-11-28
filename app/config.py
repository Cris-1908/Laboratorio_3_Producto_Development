"""Configuración leída del entorno (.env). Nunca se escriben credenciales en el código."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "google/gemini-3.5-flash-lite"
    openrouter_fallback_model: str = ""
    llm_metodo_salida: str = "json_schema"  # json_schema | function_calling
    llm_timeout_s: float = 20.0
    llm_reintentos: int = 1
    llm_razonamiento: str = "low"     # esfuerzo de razonamiento; vacío = no enviar
    llm_temperatura: str = ""         # vacío = no enviar (algunos modelos no la admiten)

    extractor: str = "llm"            # llm | reglas (línea base sin modelo)
    prompt_version: str = "v3"        # v1 | v2 | v3
    verificador_catalogo: bool = True

    datos_dir: str = "data"
    mlflow_tracking_uri: str = ""
    mlflow_experimento: str = "novadistribuidora"


@lru_cache
def ajustes() -> Ajustes:
    return Ajustes()
