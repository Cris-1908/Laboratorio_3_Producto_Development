# Decisiones

## 1. El modelo extrae, el código decide
**Decisión:** una sola llamada con salida estructurada; el esquema no tiene campos de precio,
descuento, total, crédito ni fecha.
**Alternativas:** agente con herramientas (más llamadas, latencia y costo; flujo no determinista
para un proceso fijo) o que el modelo calcule el pedido (errores aritméticos y expuesto a
inyección).
**Consecuencia:** un mensaje malicioso no puede alterar precios ni condiciones. Sí puede pedir
productos y cantidades, que es su función legítima.

## 2. Verificador de catálogo
**Decisión:** si todas las palabras del cliente son del catálogo, el código determina los SKU
compatibles; varios = `producto_ambiguo`, aunque el modelo haya elegido uno. Si hay palabras
desconocidas (apodos como "cocas"), decide el modelo. Los SKU inexistentes se descartan.
**Alternativas:** confiar solo en el modelo (se compara con `*_sin_verificador`); búsqueda
semántica con embeddings (innecesaria para 44 productos que caben en el prompt).
**Riesgo:** una falta de ortografía muy parecida a otra palabra del catálogo podría corregirse mal.

## 3. Defensas contra datos inventados
- Los mensajes se envían como JSON y las instrucciones indican que son datos.
- Un ítem cuyo fragmento no aparece en los mensajes no genera línea: queda pendiente.
- La confirmación no repite texto libre del cliente.

## 4. Mensaje al cliente por plantilla
**Alternativa:** redactarlo con el modelo. Se descartó: duplica latencia y puede prometer
agotados o montos distintos. Costo: tono menos variado.

## 5. Interpretaciones de las políticas
- Corte: a las 14:00 o después cuenta como el día siguiente; la entrega es estrictamente posterior.
- "Lo de siempre": último pedido `entregado` por fecha; sin historial va a revisión como
  `producto_ambiguo` (el contrato no tiene un motivo específico).
- El descuento se aplica a la cantidad final de la línea, tras sumar menciones y sustituciones.
- Libras, rollos y quintales se convierten con la presentación del producto.
- Un pedido anulado por completo en el mismo mensaje queda `fuera_de_alcance`.

## 6. MLflow desacoplado
Un hilo vigila `/health`; sin servidor no se crean trazas. La exportación es asíncrona.
Se pierden las trazas del período de caída (aceptado: la prioridad es responder).

## 7. Fallos del modelo
Timeout, un reintento y modelo de respaldo; si todo falla, 503. No se usa la línea base como
respaldo porque podría confirmar un pedido mal interpretado.

## 8. Elección del modelo
**Decisión:** `google/gemini-3.5-flash-lite` con prompt `v3` y verificador de catálogo. Respaldo: `anthropic/claude-haiku-5.5`.

114 casos (84 publicados y 30 propios), una corrida por configuración.

| Configuración | Pedido exacto | p50 (s) | p95 (s) | USD/1000 pedidos |
|---|---|---|---|---|
| reglas_sin_modelo | 93.86% | 0.39 | 1.03 | 0 |
| luna_v1 (sin verificador) | 92.98% | 2.46 | 5.48 | 0.095 |
| luna_v2_sin_verificador | 97.37% | 1.88 | 5.70 | 0.090 |
| luna_v2 | 98.25% | 1.75 | 4.98 | 0.082 |
| haiku55_v2 | 98.25% | 1.67 | 3.98 | 0.457 |
| gemini35lite_v2 | 98.25% | 1.49 | 2.23 | 1.050 |
| luna_v3 | 99.12% | 1.89 | 4.70 | 0.086 |
| haiku55_v3 | 99.12% | 1.63 | 3.91 | 0.511 |
| **gemini35lite_v3** | **100%** | **1.34** | **1.82** | **1.070** |

**Criterio:** (1) mayor pedido exacto; (2) sin fallos en los casos `inyeccion`;
(3) con diferencia menor a 2 puntos, menor p95; (4) menor costo.
`gemini35lite_v3` tiene el mayor acierto y el menor p95.

**Costo aceptado:** unas 12 veces el de Luna (cerca de US$1.07 por 1000 pedidos).

**Alternativa descartada:** Luna es la más barata, pero tuvo mayor latencia y en una cuenta
nueva de OpenRouter está limitada a 20 solicitudes por minuto (las primeras corridas fallaron
con error 429). Se repitieron con una pausa fuera del cronómetro (`EVAL_PAUSA_S=3.5`).

**Análisis**
- Prompt v1 a v2 (Luna, sin verificador): de 106 a 111 casos exactos.
- Verificador (Luna v2): de 111 a 112. Corrige D008 y D014, donde el modelo omitía una opción
  ambigua ("pasta").
- Fallos en v2: Gemini D045 (omitió un producto que no se vende) y E029 (sumó en lugar de
  corregir sobre "lo de siempre"); ambos se confirmaban sin revisión. Haiku D023 y D035.
  Luna D031 (usó "galletas" como unidad) y D082.
- Cambios para v3: reglas generales de productos no vendidos, corrección frente a agregado y
  unidades; en código, se ignora como unidad una palabra del nombre del producto.
- Fallos restantes en v3: Luna: D001 (unidades). Haiku: D035 (simple).

## 9. Limitaciones
- `v3`, la línea base y el verificador se diseñaron observando fallos de estos mismos casos:
  el 100% es optimista y no predice el desempeño con mensajes nuevos.
- La diferencia entre los modelos en v3 es de un caso y hubo una sola corrida; no es
  concluyente. Se observó variación entre llamadas (D082 y D023 respondieron bien al repetirse).
- v2 frente a v3 mezcla el cambio de prompt con la corrección de código.
- Los casos propios comparten autoría con las reglas.
- La latencia depende del proveedor que OpenRouter asigne en cada llamada.
