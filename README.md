# Simple Portfolio – rebalanceo

Solución al desafío de Fintual: una clase `Portfolio` con una colección de `Stock`s, una asignación objetivo (ej. 40% META, 60% AAPL) y un método `rebalance` que indica qué vender y qué comprar para volver a esa asignación.

```bash
pip install pytest
python example.py      # demo
python -m pytest -q    # 15 tests
```

```python
portfolio = Portfolio(
    holdings={meta: 10, tsla: 4},
    allocation={meta: "0.4", aapl: "0.6"},
    cash=500,
)
plan = portfolio.rebalance()   # no modifica nada: devuelve las órdenes
print(plan)
# SELL 4.772045 META @ 612.40 (= 2922.40)
# SELL 4 TSLA @ 345.00 (= 1380.00)
# BUY  20.962025 AAPL @ 229.10 (= 4802.40)
portfolio.apply(plan)          # ejecuta
```

## Cómo funciona

1. Toma **una sola foto de precios** (`current_price()` de cada acción tenida o asignada), así todo el cálculo usa precios consistentes.
2. Valor total = caja + Σ acciones × precio.
3. Para cada acción: objetivo = valor total × peso ÷ precio, **redondeado hacia abajo**.
4. Diferencia con lo que se tiene → orden de venta o compra. Las ventas van primero, porque financian las compras.

## Decisiones y por qué

| Decisión | Razón |
|---|---|
| `Decimal` en vez de `float` | Es plata de personas: `0.1 + 0.2 != 0.3` no es aceptable. Los floats de entrada se convierten vía `str` para no arrastrar error binario. |
| `rebalance()` es puro, `apply()` ejecuta | Separar decidir de ejecutar: el plan se puede revisar, registrar o simular antes de mover un peso. También hace que los tests sean simples. |
| `Stock` recibe un *price provider* | El enunciado pide asumir `current_price()`. Inyectar la fuente de precios permite tests con precios fijos y conectar una API real sin tocar `Portfolio`. |
| Acciones fuera de la asignación → se venden enteras | Si ya no están en la estrategia, su objetivo es 0 (incluido el polvo fraccional). |
| Pesos pueden sumar < 1 | El resto queda en caja a propósito. Sumar > 1, pesos negativos o asignación vacía lanzan `ValueError`. |
| Fracciones de acción por defecto (6 decimales) | Así opera un fondo. Con `fractional=False` se redondea a acciones enteras y puede sobrar caja. |
| Redondeo hacia abajo | Garantiza que el plan nunca gaste más caja de la que tiene. |
| `min_trade_value` | Evita órdenes ínfimas donde el costo de transacción supera el beneficio. Si se salta una venta chica, las compras se recortan a la caja realmente disponible (hay un test para ese caso). |
| Precio faltante falla fuerte | Rebalancear con un precio inventado es peor que no rebalancear. |
| Salida ordenada por ticker | Mismo input → mismo plan; facilita tests y auditoría. |

## Fuera de alcance (a propósito)

- Costos de transacción, impuestos y slippage: el plan usa el precio de la foto.
- Con acciones enteras, la caja sobrante no se reinvierte de forma greedy en la acción más subponderada; sería la siguiente mejora.
- Posiciones cortas.

## Uso de IA

Usé Claude como apoyo para discutir el diseño y escribir los tests. La conversación está aquí: `<link a la conversación>`.
