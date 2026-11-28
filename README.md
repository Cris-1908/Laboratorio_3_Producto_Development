# NovaDistribuidora · Toma de pedidos por WhatsApp (Lab 3)

API que convierte mensajes informales en pedidos estructurados. El modelo (LangChain +
OpenRouter) **solo interpreta el texto**; productos, cantidades, precios, descuentos,
crédito, fechas y mensaje al cliente los calcula código probado.

```
mensajes -> [LLM: extracción estructurada] -> [verificador de catálogo] -> [políticas] -> respuesta
                 \_____________________ trazas en MLflow ______________________/
```

## 1. Requisitos
Docker con Docker Compose y una clave de OpenRouter.

## 2. Datos
Descomprimir los archivos publicados en `data/`, conservando esta estructura
(no se versionan ni entran en la imagen):

```
data/
├── datos/            productos, sinonimos, precios_escala, clientes, historial_pedidos (.parquet)
├── ejemplos/         mensajes_dev.jsonl
├── politicas.md
└── catalogo_problemas.md
```

## 3. Levantar
```bash
cp .env.example .env        # colocar OPENROUTER_API_KEY
docker compose up --build
```
- API: http://localhost:8000/docs
- MLflow: http://localhost:5000

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/v1/pedidos/interpretar -H 'content-type: application/json' \
  -d '{"cliente_id":"C001","fecha_hora":"2026-11-23T15:20","mensajes":["2 fardos de kola 600 y una caja de aceite"]}'
```

| Código | Caso |
|---|---|
| 200 | Pedido interpretado |
| 404 | Cliente inexistente |
| 422 | Solicitud inválida (con motivo) |
| 503 | Modelo o datos no disponibles |

## 4. Pruebas (no usan el modelo)
```bash
docker compose run --rm --no-deps api python -m pytest -p no:cacheprovider
```

## 5. Reproducir la evaluación
Con los servicios levantados. **Consume créditos** (excepto `reglas_sin_modelo`).
```bash
docker compose exec api python -m evaluacion.evaluar --solo gemini35lite_v3 --limite 5   # prueba rápida
docker compose exec api python -m evaluacion.evaluar                            # comparación completa
```
- Si el modelo limita las solicitudes por minuto (error 429), agregar `-e EVAL_PAUSA_S=3.5`
  después de `exec`.
- Casos: `data/ejemplos/mensajes_dev.jsonl` (publicados) y `evaluacion/casos_propios.jsonl` (propios).
- Configuraciones: `evaluacion/configuraciones.json` (copiada en la imagen: reconstruir si cambia).
- Resultados: `evidencia/comparacion.md`, `.csv` y detalle por caso; en MLflow, experimento
  `novadistribuidora-evaluacion`.

Calificadores por código: estado, líneas, total, fecha, sustituciones, pendientes (motivo y
opciones; el fragmento `texto` es libre), motivos, pedido exacto y coherencia del mensaje.

## 6. Operación
- `docker compose stop mlflow`: la API sigue respondiendo y `/health` devuelve `degradado`.
  `docker compose start mlflow` recupera las trazas automáticamente.
- Modelos con salida estructurada y precios: `docker compose exec api python -m scripts.modelos flash`.
- Si OpenRouter responde que no hay proveedores para los parámetros, dejar vacío
  `LLM_RAZONAMIENTO` o usar `LLM_METODO_SALIDA=function_calling`.

## Estructura
| Ruta | Contenido |
|---|---|
| `app/modelo.py`, `prompts.py`, `extraccion.py` | Cadena LangChain y esquema de salida |
| `app/catalogo.py` | Verificador de productos y ambigüedad |
| `app/motor.py` | Políticas de negocio |
| `app/mensaje.py` | Confirmación al cliente |
| `app/observabilidad.py` | MLflow tolerante a fallos |
| `app/reglas.py` | Línea base sin modelo (solo comparación) |
| `evaluacion/`, `tests/`, `evidencia/` | Evaluación, pruebas y evidencia |
