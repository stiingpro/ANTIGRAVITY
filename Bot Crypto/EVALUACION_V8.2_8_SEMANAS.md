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

