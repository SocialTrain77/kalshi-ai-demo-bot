import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

BASE = "https://external-api.kalshi.com/trade-api/v2"
STATE = Path("paper_state.csv")
MAX_TRADE_DOLLARS = 5.00
STARTING_CASH = 100.00
MIN_VOLUME_24H = 10
MIN_EDGE = 0.025
MIN_CONFIDENCE = 0.60

st.set_page_config(page_title="Kalshi AI — Demo Trader", layout="wide")
st.title("Kalshi AI — Demo / Paper Trader")
st.caption("Automatic simulated trading only. No API keys, no real orders, and no real money.")

def get_markets():
    r = requests.get(
        f"{BASE}/markets",
        params={"status": "open", "limit": 1000},
        timeout=20,
        headers={"User-Agent": "Kalshi-Paper-Trader/0.1"},
    )
    r.raise_for_status()
    payload = r.json()
    return payload.get("markets", [])

def num(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default

def cents_to_prob(v):
    if v is None or v == "":
        return None
    return float(v)

def market_rows(markets):
    rows = []

    crypto_words = [
        "bitcoin", "btc", "ethereum", "eth",
        "crypto", "solana", "doge", "dogecoin",
        "cryptocurrency"
    ]

    sports_words = [
        "nfl", "nba", "mlb", "nhl", "football",
        "basketball", "baseball", "soccer",
        "tennis", "golf", "sports", "ufc",
        "hockey", "college football"
    ]

    economics_words = [
        "inflation", "cpi", "interest rate",
        "federal reserve", "fed", "gdp",
        "unemployment", "jobs report",
        "treasury", "economic", "recession",
        "pce", "payroll"
    ]

    allowed = crypto_words + sports_words + economics_words

    for m in markets:
        market_text = " ".join(
            str(m.get(k, ""))
            for k in (
                "title", "subtitle", "category",
                "event_ticker", "ticker"
            )
        ).lower()

        if not any(word in market_text for word in allowed):
            continue

        yes_bid_raw = m.get("yes_bid_dollars")
if yes_bid_raw is None:
    yes_bid_raw = m.get("yes_bid")

yes_ask_raw = m.get("yes_ask_dollars")
if yes_ask_raw is None:
    yes_ask_raw = m.get("yes_ask")

yes_bid = cents_to_prob(yes_bid_raw)
yes_ask = cents_to_prob(yes_ask_raw)

if yes_bid is not None and yes_bid > 1:
    yes_bid /= 100

if yes_ask is not None and yes_ask > 1:
    yes_ask /= 100

        if yes_bid is None or yes_ask is None:
            continue

        spread = yes_ask - yes_bid
        mid = (yes_bid + yes_ask) / 2

        volume = num(m.get("volume_24h_fp", 0))

        rows.append({
            "ticker": m.get("ticker", ""),
            "title": m.get("title", ""),
            "category": m.get("category", ""),
            "yes_bid": yes_bid,
            "yes_ask": yes_ask,
            "mid": mid,
            "spread": spread,
            "volume_24h": volume,
            "close_time": m.get("close_time", "")
        })

    return rows

def load_state():
    if STATE.exists():
        try:
            return pd.read_csv(STATE)
        except Exception:
            pass
    return pd.DataFrame(columns=[
        "ticker", "title", "side", "entry_price", "contracts",
        "cost", "status", "opened_at", "last_price"
    ])

def save_state(df):
    df.to_csv(STATE, index=False)

def assess_signal(row, history):
    # Transparent baseline heuristic, not a trained predictive model.
    # It only uses repeated observed midpoint snapshots.
    prior = history.get(row["ticker"], [])
    prior.append(row["mid"])
    history[row["ticker"]] = prior[-8:]
    if len(prior) < 4:
        return None
    drift = prior[-1] - prior[0]
    # The model only follows a modest observed move; wide spreads are rejected.
    if row["spread"] > 0.08 or row["volume_24h"] < MIN_VOLUME_24H:
        return None
    if drift >= 0.025 and row["mid"] < 0.90:
        return {"side": "YES", "price": row["yes_ask"], "edge": drift, "confidence": min(0.90, 0.55 + abs(drift)*5)}
    if drift <= -0.025 and row["mid"] > 0.10:
        return {"side": "NO", "price": 1-row["yes_bid"], "edge": abs(drift), "confidence": min(0.90, 0.55 + abs(drift)*5)}
    return None

def open_paper_trade(state, row, signal, cash):
    price = signal["price"]
    if price <= 0 or price >= 1:
        return state, cash, False
    # Limit max cost (not maximum possible loss) to $5 per simulated position.
    contracts = int(MAX_TRADE_DOLLARS // price)
    if contracts < 1:
        return state, cash, False
    cost = round(contracts * price, 2)
    if cost > MAX_TRADE_DOLLARS or cost > cash:
        return state, cash, False
    if ((state["ticker"] == row["ticker"]) & (state["status"] == "OPEN")).any():
        return state, cash, False
    new = {
        "ticker": row["ticker"], "title": row["title"],
        "side": signal["side"], "entry_price": price,
        "contracts": contracts, "cost": cost, "status": "OPEN",
        "opened_at": datetime.now(timezone.utc).isoformat(),
        "last_price": price,
    }
    state = pd.concat([state, pd.DataFrame([new])], ignore_index=True)
    return state, round(cash-cost, 2), True

if "history" not in st.session_state:
    st.session_state.history = {}
if "cash" not in st.session_state:
    st.session_state.cash = STARTING_CASH
if "initialized" not in st.session_state:
    st.session_state.initialized = True

state = load_state()
st.sidebar.header("Risk controls")
st.sidebar.metric("Max simulated cost / trade", "$5.00")
st.sidebar.metric("Paper starting cash", f"${STARTING_CASH:.2f}")
st.sidebar.metric("Paper cash this session", f"${st.session_state.cash:.2f}")
st.sidebar.write("Strategy: short-term midpoint drift + spread and volume filters.")
st.sidebar.write("All categories are scanned; only markets with usable quotes qualify.")

c1, c2 = st.columns([1, 1])
with c1:
    refresh = st.button("Scan markets now", type="primary", use_container_width=True)
with c2:
    auto = st.toggle("Auto-scan every 30 seconds", value=False)

if refresh or auto or "last_scan" not in st.session_state:
    try:
        with st.spinner("Loading open Kalshi markets..."):
            raw = get_markets()

            if raw:
                st.subheader("API Diagnostics")
                st.write("Markets received:", len(raw))
                st.json({
                    "available_fields": list(raw[0].keys()),
                    "volume_fp": raw[0].get("volume_fp"),
                    "open_interest_fp": raw[0].get("open_interest_fp"),
                    "volume_24h_fp": raw[0].get("volume_24h_fp"),
                    "volume_24h": raw[0].get("volume_24h"),
                    "volume": raw[0].get("volume")
                })
        rows = market_rows(raw)
        st.session_state.last_scan = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state.market_rows = rows
        # Keep history across refreshes and automatically simulate qualifying entries.
        signals = []
        for row in rows:
            sig = assess_signal(row, st.session_state.history)
            if sig and sig["edge"] >= MIN_EDGE and sig["confidence"] >= MIN_CONFIDENCE:
                signals.append((row, sig))
        new_count = 0
        for row, sig in signals:
            state, st.session_state.cash, opened = open_paper_trade(
                state, row, sig, st.session_state.cash
            )
            new_count += int(opened)
        save_state(state)
        st.session_state.new_count = new_count
    except Exception as e:
        st.error(f"Market scan failed: {e}")
        st.stop()

st.caption(f"Last scan: {st.session_state.get('last_scan', 'Not yet scanned')}")
st.success(f"Scan complete. New simulated positions this scan: {st.session_state.get('new_count', 0)}")

rows = st.session_state.get("market_rows", [])
df = pd.DataFrame(rows)
if not df.empty:
    st.subheader("Current market snapshot")
    st.write(f"Markets with valid two-sided quotes: {len(df)}")
    st.dataframe(
        df.sort_values("volume_24h", ascending=False).head(100),
        use_container_width=True, hide_index=True
    )
else:
    st.info("No markets with valid two-sided quotes were returned.")

st.subheader("Open simulated positions")
state = load_state()
open_positions = state[state["status"] == "OPEN"] if not state.empty else state
if open_positions.empty:
    st.info("No simulated positions yet. The bot waits for repeated price snapshots before it can form a signal.")
else:
    st.dataframe(open_positions, use_container_width=True, hide_index=True)

st.subheader("Paper trading ledger")
if not state.empty:
    st.dataframe(state.sort_values("opened_at", ascending=False), use_container_width=True, hide_index=True)
else:
    st.info("No paper trades recorded.")

st.warning(
    "Important: this is a starter paper-trading strategy, not a validated AI model. "
    "It does not submit orders, does not model Kalshi fees or queue position, and "
    "does not guarantee that simulated fills are achievable. Keep it in demo mode."
)

if auto:
    time.sleep(30)
    st.rerun()
