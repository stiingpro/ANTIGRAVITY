---
name: quant-desk-pro
description: >-
  Protocolo cuantitativo institucional a costo $0 para Bot Crypto (flujo de derivados Binance Futures,
  carry/pairs trading descorrelacionado, reconciliación obligatoria Vivo vs Modelo, filtro macro/liquidez,
  indicadores Pro locales CVD/Volume Profile POC/Squeeze y validación multi-año 2022-2026).
  Activar siempre que se auditen resultados, se evalúen estrategias o se propongan mejoras del bot.
---

# Quant Desk Pro ($0 Cost Institutional Protocol)

Protocolo obligatorio para auditar y evolucionar el proyecto **Bot Crypto** usando exclusivamente APIs públicas gratuitas (`https://fapi.binance.com` y datos públicos macro), sin modificar estrategias activas durante su ventana de evaluación.

## Las 5 Capacidades Permanentes (`$0`)

1. **Flujo de Derivados Binance (`core/quant_intelligence.py`):**
   - Leer `Open Interest` (`oi_chg_24h_pct`), `Funding Rate` APR (actual y 7d), `Top Traders L/S Position Ratio`, `Global L/S Account Ratio` y `Taker Buy/Sell Ratio`.
   - Clasificar régimen: `REAL_TREND`, `SQUEEZE_RISK`, `DELEVERAGING` o `NEUTRAL`.
2. **2ª Pierna Descorrelacionada (Carry & Pairs Trading):**
   - Ranking de **Carry / Funding APR** promedio 7d para detectar dónde cobra el lado corto/largo.
   - Escáner de **Spread Z-Score (20 velas 4H)** en pares naturales (`ETH/BTC`, `SOL/BTC`, `PAXG/BTC`, `BCH/ETH`, `UNI/SUI`); alertas cuando `|Z| >= 1.8`.
3. **Reconciliación Obligatoria Vivo vs Modelo:**
   - **Antes** de culpar o modificar una estrategia, ejecutar siempre:
     `py -m core.quant_intelligence --reconcile`
   - Compara posiciones reales de Binance Demo Testnet (excluyendo los 2 residuos conocidos `-2022`: `BTCUSDT 0.005` y `TAOUSDT 2.65`), PnL realizado y comisiones contra el walk-forward teórico de `V9CTAStrategy`.
4. **Filtro de Calendario Macro y Liquidez:**
   - Identifica ventanas de baja liquidez (Navidad/Año Nuevo `21-dic -> 02-ene`, fines de semana, reuniones FOMC y primer viernes de mes NFP) más lectura de `VIX`/`DXY` si está disponible.
5. **Indicadores Pro Locales ($0) & Validación Multi-Año (2022–2026):**
   - **Indicadores Pro en Python** (sobre velas `4H` cerradas `klines[:-1]`): `CVD Taker Delta`, `Volume Profile (POC, VAH, VAL)`, y `Squeeze Momentum` (Bollinger 20/2.0 dentro de Keltner 20/1.5 ATR).
   - **Laboratorio Multi-Año:** ejecutar `py backtest_multiyear.py` para validar cualquier hipótesis sobre 2022–2026 por año calendario y comparar costo real **Taker vs Maker/Limit**.

## Comandos Rápidos

```powershell
$env:PYTHONIOENCODING="utf-8"
py -m core.quant_intelligence --full          # Las 5 capacidades en vivo
py -m core.quant_intelligence --reconcile     # Solo auditoría Vivo vs Modelo
py -m core.quant_intelligence --derivatives   # Solo flujo de derivados + Indicadores Pro
py -m core.quant_intelligence --pairs         # Solo Carry / Funding y Pairs Trading
py backtest_multiyear.py                      # Validación multi-año 2022-2026 + Maker vs Taker
```

## Reglas de Disciplina
- Nunca evaluar una estrategia tendencial por 1–2 semanas aisladas (exigir muestra >= 20–30 trades cerrados).
- Nunca modificar `engines/v9_cta/strategy.py`, `demo_trifecta_2026.py`, `main.py` o hacer `git push` sin aprobación explícita durante la ventana de evaluación activa de 60–90 días.
- Cero paywall bypass ni scraping no autorizado de TradingView: toda la inteligencia técnica se calcula localmente sobre datos oficiales gratuitos.
