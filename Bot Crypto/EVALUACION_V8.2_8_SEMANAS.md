# Evaluación Trifecta: Etapa 1 (V8.2) Cerrada y Etapa 2 (V8.3 Modo Bull Run) Activa

Documento de auditoría actualizado el **20-nov-2026** tras superar las 30 operaciones por motor (152 trades totales).

---

## 1. Cierre de Etapa 1 — V8.2 en Crash Bajista (14-oct al 20-nov-2026 | 37 días)
- **Mercado (Benchmark):** Bitcoin cayó **`-27.24%`** (`$81,641` -> `$59,372`, `RSI 1D = 17.7`), promedio 16 activos **`-26.47%`**.
- **Resultado V8.2 (sin filtros V8.3):**
  - **Total Portafolio:** **`$3,113.00 / $3,000.00` (`+3.77%` ROI | `+$113.00 USD` | `100W / 52L`)** — `+31.01 pts` sobre BTC.
  - **B1 (`$600`):** `$610.84` (`+1.81%`, `27W / 16L`).
  - **B2 (`$1,200`):** `$1,508.62` (`+25.72%`, `59W / 19L`). Lastre detectado: `CLUSDT` Petróleo (`-$30.65`) y mechas de short-squeeze en piso (`ROC 15d <= -22%`).
  - **B3 (`$1,200`):** `$993.54` (`-17.21%`, `14W / 17L`). Falla detectada: compraba en régimen `BEAR` sin exigir capitulación diaria (`RSI 1D <= 21`) ni confirmación de giro (`Close > High previo`).

---

## 2. Inicio de Etapa 2 — V8.3 "Escudo Macro & Modo Bull Run" (20-nov al 25-dic-2026)

### Mejoras Aplicadas en V8.3
1. **Motor B3 (`engines/b3_anchor/strategy.py`):**
   - **Escudo Macro `BEAR`:** Cuando el activo o Bitcoin está bajo su `EMA200` (`GLOBAL_REGIME == "BEAR"`), `B3` bloquea compras prematuras y solo entra en `LONG` si hay **Capitulación Extrema Real** (`RSI 1D <= 21.0` o `RSI 4H <= 22.5` + `Z 4H <= -2.20` con vela verde) o **Confirmación de Giro Alcista** (`Close 4H > High previo` con salto de `RSI >= +2.5` pts o reconquista de `EMA20 4H`).
2. **Motor B2 (`engines/b2_resilience/engine.py` y `strategy.py`):**
   - **Rotación de Cartera:** Entra **`SUIUSDT`** en reemplazo de **`CLUSDT`** (Petróleo).
   - **Filtro Anti-Short-Squeeze en Suelo:** Si un activo ya cayó `ROC 15d <= -22.0%` y su `RSI(1H) < 34`, bloquea abrir nuevos `SHORT` tardíos en el piso.
   - **Modo Bull Run (TP `5.5x ATR` + Trailing Stop `EMA20 4H`):** Después de cobrar el 50% al `+4%` y superar `+8%` de ROI, el 50% restante ajusta su Stop Loss dinámicamente detrás de la `EMA20(4H)` para surfear tendencias completas.
3. **Motor B1 (`engines/b1_sprint/strategy.py`):**
   - **Desbloqueo en Suelo de Capitulación (`btc_capitulation_floor`):** Cuando `BTC RSI(1D) <= 21.0`, permite a `B1` cazar rebotes `LONG` extremos (`Z < -1.85` + ruptura de `High` en `5m`) aunque `B2` aún tenga `SHORT`s abiertos.

### Línea Base Oficial V8.3 al 20-nov-2026 (14:17 hrs — Sin ganancias retroactivas)
- **Equity Total Portafolio al inicio de V8.3:** **`$2,880.00 / $3,000.00` (`-4.00%` ROI | `-$120.00 USD`)**
  - **B1 (`$600`):** `$587.32` (`-2.11%` | `3W / 5L` | `0/3` abiertas)
  - **B2 (`$1,200`):** `$1,316.22` (`+9.69%` | `14W / 7L` | `4/4` abiertas con precio de entrada de hoy `$0.00` flotante: `SHORT SUIUSDT` @ `$0.6472`, `SHORT HYPEUSDT` @ `$61.1130`, `SHORT UNIUSDT` @ `$4.4160`, `SHORT ETHUSDT` @ `$1,630.72`)
  - **B3 (`$1,200`):** `$976.46` (`-18.63%` | `14W / 17L` | `4/4` abiertas: `LONG BTCUSDT`, `LONG QQQUSDT`, `LONG PAXGUSDT`, `LONG COPPERUSDT`)

---

## 3. Cierre de Etapa 2 (V8.3) e Inicio de Etapa 3 — V8.4 "Clean R:R, Anti-Whipsaw & Full Testnet Sync" (02-dic-2026)

### Resultado Real Honesto de Etapa 2 — V8.3 en Sierra (20-nov al 02-dic-2026 | 12 días)
- **Total Portafolio V8.3:** **`$2,726.88 / $3,000.00` (`-9.10%` ROI | `-$153.12` en la etapa | `77W / 50L`)**
  - **B1 (`15m` Rango):** `$531.45` (`-11.42%` | `-$55.87` en etapa | `19W / 33L`) — ruido intradía sin cooldown + `BNBUSDT` (`-$20.58`, `0W/7L` en Testnet).
  - **B2 (`1H/4H` Tendencia):** `$1,119.44` (`-6.71%` | `-$196.78` en etapa | `42W / 14L`) — R:R invertido (`+$8.06` win vs `-$37.17` loss por corte prematuro 50% en `+4%` + `SL` sin tope hasta `7.9%` + regla `V-Rebote 48h` que compró techos).
  - **B3 (`4H` Wyckoff + Escudo BEAR):** `$1,075.99` (`-10.33%` | **`+$99.53` en etapa** | `16W / 3L`, `84%` WR) — único motor ganador en la etapa gracias al Escudo Macro `BEAR`.

### Mejoras Aplicadas en V8.4 (02-dic-2026)
1. **Asignación de Capital (`$3,000` Base):** `10%` B1 (`$300`), `45%` B2 (`$1,350`), `45%` B3 (`$1,350`).
2. **Motor B1 (`1H` Estructural + Cooldown):** Pasa de `15m` a `1H` (`Z >= 1.65`), `2x`, máximo `2` cupos, cooldown de `6h` tras SL, sin cobro parcial prematuro (`+5%` breakeven). Sale `BNBUSDT`; quedan **`SOLUSDT`, `LINKUSDT`**.
3. **Motor B2 (Clean R:R + Anti-Whipsaw + Cartera Cripto Pura):**
   - Eliminada la persecución de `V-Rebote 48h`. Alineación estricta `> EMA50/200 (4H)` para `LONG` y `< EMA50/200 (4H)` para `SHORT`, con filtro de tendencia `ADX(4H) >= 24.0` y límite de extensión `48h`.
   - Tope duro de Stop Loss (`2.0%–3.2%` en precio) y Take Profit `>= 7.5%` (`R:R >= 1 : 2.35`), apalancamiento fijo `2x`.
   - Sin corte prematuro al `+4%`: breakeven `+1.5%` al alcanzar `+10%` ROI y Trailing `EMA20(4H)` desde `+14%` ROI. Cooldown `16h` tras SL.
   - Cartera de 6 criptos 100% operables en Testnet y Mainnet: **`ETHUSDT`, `BCHUSDT`, `XRPUSDT`, `UNIUSDT`, `SUIUSDT`, `HYPEUSDT`** (salen `NVDAUSDT`, `RENDERUSDT`, `TAOUSDT`, `XAGUSDT`).
4. **Motor B3 (Wyckoff Vault):** Mantiene Escudo Macro `BEAR` V8.3 y los 5 activos (`BTCUSDT`, `PAXGUSDT`, `COPPERUSDT`, `SPYUSDT`, `QQQUSDT`); sube gatillo de cobro parcial del 50% de `+4%` a `+6%` ROI y breakeven Nivel 2 en `+10%` ROI, con cooldown `8h` tras SL.
5. **Sincronización Bidireccional Binance Demo Testnet (`sync_positions_to_binance_demo_api`):** Cierra posiciones huérfanas al salir de `open_positions`, usa `tickSize` real en SL/TP (`format_price`) y actualiza la orden `STOP_MARKET` en el exchange al mover breakeven/trailing.

### Línea Base Oficial V8.4 al 02-dic-2026 (Sin ganancias retroactivas)
- **Equity Total Portafolio al inicio de V8.4:** **`$2,726.88 / $3,000.00` (`-9.10%` ROI | `-$273.12 USD`)**
  - **B1 (`$300` base):** `$265.73` (`-11.42%` | `-$34.27`)
  - **B2 (`$1,350` base):** `$1,259.37` (`-6.71%` | `-$90.63`)
  - **B3 (`$1,350` base):** `$1,201.78` (`-10.98%` / `-10.33%` | `-$148.22`)

---

## 4. Auditoría Intermedia V8.4 (02-dic al 13-dic-2026) y Ajuste V8.4.1

### Desempeño de Etapa 3 — V8.4 en Capitulación + Rebote (11 días)
- **Mercado (Benchmark):** Bitcoin cayó **`-19.61%`** (`$59,574` -> mínimo `$40,797` el 05-dic -> `$47,889` actual, `RSI 1W = 28.3`).
- **Resultado Walk-Forward V8.4 (los 3 motores positivos):** **`$2,726.88 -> $2,843.93` (`+$117.05 USD` | `+4.29%` en etapa | `-5.20%` total | `+23.9 pts` alpha vs BTC)**
  - **B1 (`$300` base, `1H`):** `$265.73 -> $275.09` (**`+$9.36` / `+3.52%`** en etapa; `3W/3L`, `AvgW +$4.53` vs `AvgL -$2.50`).
  - **B2 (`$1,350` base, `Clean R:R`):** `$1,259.37 -> $1,350.63` (**`+$91.26` / `+7.25%`** en etapa; R:R corregido de `0.22:1` a **`2.49:1`**, `AvgW +$47.64` vs `AvgL -$19.11`). Capturó los TPs del crash 05-dic (`SUI +$77.14`, `BCH +$75.12`, `ETH +$67.44`) y cedió `-$114` en shorts tardíos tras el rebote (09–13 dic).
  - **B3 (`$1,350` base, `Wyckoff + Escudo BEAR`):** `$1,201.78 -> $1,218.21` (**`+$16.43` / `+1.37%`** en etapa; `5W/3L`, ganancia en `PAXGUSDT +$19.27` y `BTCUSDT +$5.48`).
- **Auditoría Real Binance Demo Testnet (02-dic al 13-dic):**
  - Balance `$4,069.41 USDT` (`$4,146.67` con flotante). Comisiones reducidas a la mitad (`-$12.69` vs `-$25.70` en V8.3).
  - Pares ganadores B2: `BCHUSDT +$47.75`, `XRPUSDT +$32.43`, `UNIUSDT +$22.58`, `ETHUSDT +$16.48` (**`+$119.24`** combinados).
  - Lastre único detectado: **`HYPEUSDT -$86.05`** (5 Stop Loss consecutivos por comportamiento idiosincrático no correlacionado).

### Mejoras Quirúrgicas Aplicadas en V8.4.1 (13-dic-2026)
1. **Retiro de `HYPEUSDT` en Motor B2:** Cartera pasa de 13 a **12 activos** (B2 queda con `ETHUSDT`, `BCHUSDT`, `XRPUSDT`, `UNIUSDT`, `SUIUSDT`). Mejora histórica en backtest 51 días de `+32.32%` a `+54.41%` en B2.
2. **Filtro Anti-Rebote Post-Capitulación + Pendiente `EMA20(4H)` en B2 (`engines/b2_resilience/strategy.py`):**
   - Bloquea nuevos `SHORT` cuando el activo ya rebotó **`>= +11%`** desde su mínimo de 7 días o cuando su **`EMA20(4H)`** gira al alza respecto a hace 3 velas (`12h`).
   - Para `LONG`, exige `ema20_4h >= ema20_4h_prev3` para no comprar techos girando a la baja.
3. **Motores B1 y B3 intactos:** Sin cambios en reglas ni activos.

### Línea Base Oficial V8.4.1 al 13-dic-2026 (Honesta, sin PnL retroactivo inventado)
- **Equity Total Portafolio al inicio de V8.4.1:** **`$2,843.93 / $3,000.00` (`-5.20%` ROI | `-$156.07 USD`)**
  - **B1 (`$300` base):** `$275.09` (`-8.30%` | `-$24.91`)
  - **B2 (`$1,350` base):** `$1,350.63` (`+0.05%` | `+$0.63`)
  - **B3 (`$1,350` base):** `$1,218.21` (`-9.76%` | `-$131.79`)



