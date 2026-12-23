# Kalshi AI — Demo / Paper Trader

This starter app scans Kalshi's **public production market data** and automatically opens **local simulated positions**. It does not connect to your account, request credentials, or place orders on Kalshi. Simulated positions are stored in `paper_state.csv`.

## Settings included
- All open markets (up to 1,000 returned by one API page)
- Automatic simulated entries
- Maximum simulated position cost: **$5 per trade**
- Starting paper cash: **$100**
- Spread and volume filters
- A transparent midpoint-drift signal (not a trained AI model)

## Run it

Requires Python 3.10+.

```bash
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows:
# .venv\Scripts\activate

pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit (usually http://localhost:8501).

## How it works
1. Fetches open markets from Kalshi's public Trade API `/markets` endpoint.
2. Keeps markets with valid YES bid/ask quotes.
3. Builds a short history of midpoint prices while the app is running.
4. Looks for a directional midpoint move, while rejecting wide spreads and low-volume markets.
5. Simulates a position using a maximum $5 cost. It never sends an order.

The first few scans build history. Keep the app open for repeated scans. Auto-scan runs every 30 seconds while enabled.

## Important limitations
- A midpoint drift rule is only a baseline heuristic. It is not an actual predictive AI model and has not been backtested.
- This simple version does not model exchange fees, slippage, queue position, settlement risk, or partial fills.
- Paper positions are not automatically settled or marked to a realized profit/loss. The ledger is for testing the entry logic only.
- Only the first 1,000 open markets are fetched; pagination and event/category enrichment are future improvements.
- Public production market data is used for scanning, but all orders are simulated locally. No Kalshi credentials are needed.

## Safety
Do not add production API credentials to this project. Before any future order execution is considered, build and test a separate authenticated **Kalshi demo-account** integration, verify fills and cancellations, add hard daily loss and exposure caps, and keep production execution disabled by default.

Official docs: https://docs.kalshi.com/
Kalshi demo: https://demo.kalshi.co/
