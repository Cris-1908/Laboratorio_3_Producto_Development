# Contexto para el agente de programación

Lab 3: API (FastAPI) que interpreta pedidos de WhatsApp con LangChain + OpenRouter,
trazas y evaluación en MLflow, todo con Docker Compose.

## Comandos
- Levantar: `docker compose up --build -d`  ·  Logs: `docker compose logs -f api`
- Pruebas: `docker compose run --rm --no-deps api python -m pytest -p no:cacheprovider`
  (el código va dentro de la imagen: `docker compose build` después de editar)
- Evaluar: `docker compose exec api python -m evaluacion.evaluar --solo <config> --limite 5`

## Reglas que no se rompen
- El contrato (`app/esquemas.py`) viene del enunciado: no cambiar nombres ni valores.
- Precios, descuentos, totales, fechas y crédito solo en `app/motor.py`, nunca en el modelo.
- La fuente de las políticas es `data/politicas.md`.
- La API responde aunque MLflow esté caído.
- Nunca leer en voz alta, imprimir ni versionar `.env`; `data/` no se versiona ni se copia a la imagen.
- Las pruebas no llaman al modelo ni requieren los datos publicados.
- No ajustar el código a un caso específico de evaluación; corregir la regla general y agregar prueba.
- No modificar `esperado` en los casos para que pasen.
- Las evaluaciones con modelo cuestan dinero: probar con `--limite` y pedir confirmación antes
  de correr todas.

## Flujo
`main.py` -> `servicio.py` -> `modelo.py` (extracción) -> `motor.py` (+ `catalogo.py`) -> `mensaje.py`
