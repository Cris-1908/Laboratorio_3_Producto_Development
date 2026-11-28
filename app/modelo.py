"""Cadena LangChain contra OpenRouter con salida estructurada."""
import json
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.config import Ajustes
from app.extraccion import Extraccion


class ErrorModelo(RuntimeError):
    pass


@dataclass
class Uso:
    modelo: str = ""
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float | None = None
    detalle: dict = field(default_factory=dict)


class ExtractorLLM:
    def __init__(self, cfg: Ajustes, sistema: str):
        if not cfg.openrouter_api_key:
            raise ErrorModelo("OPENROUTER_API_KEY no está configurada")
        self.sistema = sistema
        nombres = [cfg.openrouter_model, cfg.openrouter_fallback_model]
        self.cadenas = [(n, self._cadena(cfg, n)) for n in nombres if n]

    @staticmethod
    def _cadena(cfg: Ajustes, modelo: str):
        # require_parameters: solo proveedores que respeten la salida estructurada.
        cuerpo = {"max_tokens": 3000, "provider": {"require_parameters": True}}
        if cfg.llm_razonamiento:
            cuerpo["reasoning"] = {"effort": cfg.llm_razonamiento}
        if cfg.llm_temperatura:
            cuerpo["temperature"] = float(cfg.llm_temperatura)
        llm = ChatOpenAI(
            model=modelo, api_key=cfg.openrouter_api_key, base_url=cfg.openrouter_base_url,
            timeout=cfg.llm_timeout_s, max_retries=cfg.llm_reintentos, extra_body=cuerpo,
        )
        extra = {"strict": True} if cfg.llm_metodo_salida == "json_schema" else {}
        return llm.with_structured_output(
            Extraccion, method=cfg.llm_metodo_salida, include_raw=True, **extra
        )

    def extraer(self, mensajes: list[str]) -> tuple[Extraccion, Uso]:
        entrada = [
            SystemMessage(self.sistema),
            # JSON: los mensajes quedan delimitados como datos.
            HumanMessage("Mensajes del cliente (JSON):\n" + json.dumps(mensajes, ensure_ascii=False)),
        ]
        errores = []
        for nombre, cadena in self.cadenas:
            try:
                r = cadena.invoke(entrada)
                if r.get("parsed") is None:
                    raise ValueError(f"salida no válida: {r.get('parsing_error')}")
                return r["parsed"], self._uso(nombre, r["raw"])
            except Exception as e:  # red, cuota, formato
                errores.append(f"{nombre}: {type(e).__name__}: {e}")
        raise ErrorModelo(" | ".join(errores))

    @staticmethod
    def _uso(nombre: str, crudo) -> Uso:
        uso = getattr(crudo, "usage_metadata", None) or {}
        meta = (getattr(crudo, "response_metadata", None) or {}).get("token_usage") or {}
        return Uso(
            modelo=nombre,
            tokens_entrada=uso.get("input_tokens", 0),
            tokens_salida=uso.get("output_tokens", 0),
            costo_usd=meta.get("cost"),
            detalle=meta,
        )
