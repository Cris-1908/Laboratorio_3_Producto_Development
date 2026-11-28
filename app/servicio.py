"""Flujo completo: extraer (modelo) -> aplicar políticas (código) -> responder."""
from dataclasses import asdict

from app.catalogo import Catalogo
from app.config import Ajustes
from app.datos import Datos
from app.esquemas import Respuesta, Solicitud
from app.modelo import ExtractorLLM
from app.motor import Motor
from app.observabilidad import Observabilidad
from app.prompts import instrucciones
from app.reglas import ExtractorReglas


class ClienteNoExiste(LookupError):
    pass


class Servicio:
    def __init__(self, cfg: Ajustes, datos: Datos, obs: Observabilidad, extractor=None):
        self.cfg, self.datos, self.obs = cfg, datos, obs
        catalogo = Catalogo(datos)
        self.motor = Motor(catalogo, cfg.verificador_catalogo)
        if extractor is None:
            extractor = (ExtractorReglas(catalogo) if cfg.extractor == "reglas"
                         else ExtractorLLM(cfg, instrucciones(cfg.prompt_version, datos)))
        self.extractor = extractor

    def interpretar(self, s: Solicitud) -> tuple[Respuesta, object]:
        cliente = self.datos.clientes.get(s.cliente_id)
        if cliente is None:
            raise ClienteNoExiste(f"El cliente {s.cliente_id} no existe")
        with self.obs.span("interpretar_pedido") as raiz:
            raiz.set_inputs(s.model_dump())
            raiz.set_attributes({"prompt_version": self.cfg.prompt_version, "verificador": self.cfg.verificador_catalogo})
            with self.obs.span("extraccion", "LLM") as sp:
                sp.set_inputs({"mensajes": s.mensajes})
                extraccion, uso = self.extractor.extraer(s.mensajes)
                sp.set_outputs(extraccion.model_dump())
                sp.set_attributes({k: v for k, v in asdict(uso).items() if k != "detalle" and v is not None})
                sp.set_attributes({"mlflow.chat.tokenUsage": {
                    "input_tokens": uso.tokens_entrada, "output_tokens": uso.tokens_salida,
                    "total_tokens": uso.tokens_entrada + uso.tokens_salida}})
            with self.obs.span("politicas", "TOOL") as sp:
                respuesta = self.motor.calcular(cliente, s.recibido, s.mensajes, extraccion)
                sp.set_outputs(respuesta.model_dump())
            raiz.set_outputs(respuesta.model_dump())
        return respuesta, uso
