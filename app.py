import pandas as pd
import yfinance as yf
import plotly.graph_objects as go
from flask import Flask, render_template
import os

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# -----------------------------
# Fear Daten laden
# -----------------------------
def load_fear_data():

    path = os.path.join(BASE_DIR, "extreme_fear_phases.csv")

    df = pd.read_csv(path)

    df["start_date"] = pd.to_datetime(df["start_date"])
    df["end_date"] = pd.to_datetime(df["end_date"])

    return df

# -----------------------------
# Bitcoin Preis laden (yfinance)
# Kostenlos, kein API-Key, Daten seit 2014
# -----------------------------
def load_btc_data():

    btc_raw = yf.download("BTC-USD", start="2014-09-17", auto_adjust=True, progress=False)

    # yfinance gibt MultiIndex zurück – flatten
    if isinstance(btc_raw.columns, pd.MultiIndex):
        btc_raw.columns = btc_raw.columns.get_level_values(0)

    df = btc_raw[["Close"]].copy()
    df.columns = ["price"]
    df.index.name = "date"
    df = df.reset_index()
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)

    return df

# -----------------------------
# Preis am nächsten Datum holen
# -----------------------------
def get_price_on_or_after(btc, target_date):

    target_date = pd.to_datetime(target_date)
    filtered = btc[btc["date"] >= target_date]

    if filtered.empty:
        return None

    return filtered.iloc[0]["price"]

# -----------------------------
# Renditen nach Fear berechnen
# -----------------------------
def calculate_returns(btc, fear):

    results = []

    for _, row in fear.iterrows():

        start = row["start_date"]

        price_start = get_price_on_or_after(btc, start)
        price_7     = get_price_on_or_after(btc, start + pd.Timedelta(days=7))
        price_30    = get_price_on_or_after(btc, start + pd.Timedelta(days=30))
        price_90    = get_price_on_or_after(btc, start + pd.Timedelta(days=90))

        if None in [price_start, price_7, price_30, price_90]:
            continue

        r7  = (price_7  / price_start - 1) * 100
        r30 = (price_30 / price_start - 1) * 100
        r90 = (price_90 / price_start - 1) * 100

        results.append([start.date(), round(r7, 2), round(r30, 2), round(r90, 2)])

    df = pd.DataFrame(results, columns=["date", "return_7d", "return_30d", "return_90d"])

    if df.empty:
        stats = {"avg_7": "-", "avg_30": "-", "avg_90": "-"}
    else:
        stats = {
            "avg_7":  round(df["return_7d"].mean(),  2),
            "avg_30": round(df["return_30d"].mean(), 2),
            "avg_90": round(df["return_90d"].mean(), 2),
        }

    return df, stats

# -----------------------------
# Chart erstellen
# -----------------------------
def create_chart(btc, fear):

    fig = go.Figure()

    # Bitcoin Linie
    fig.add_trace(
        go.Scatter(
            x=btc["date"],
            y=btc["price"],
            name="Bitcoin Price (USD)",
            line=dict(color="#f7931a", width=1.5),
        )
    )

    # Rote Zonen für Extreme Fear
    for _, row in fear.iterrows():
        fig.add_vrect(
            x0=row["start_date"],
            x1=row["end_date"],
            fillcolor="red",
            opacity=0.15,
            line_width=0,
        )

    # Marker am Start jeder Fear-Phase
    y_values = [get_price_on_or_after(btc, d) for d in fear["start_date"]]

    fig.add_trace(
        go.Scatter(
            x=fear["start_date"],
            y=y_values,
            mode="markers",
            marker=dict(color="red", size=7, symbol="circle"),
            name="Fear Phase Start",
        )
    )

    fig.update_layout(
        title="Bitcoin Price vs. Extreme Fear Phases",
        xaxis_title="Datum",
        yaxis_title="BTC Preis (USD)",
        yaxis_type="log",          # Log-Skala = viel besser lesbar über mehrere Jahre
        template="plotly_dark",
        height=700,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=60, r=20, t=60, b=40),
    )

    return fig.to_html(full_html=False)

# -----------------------------
# Dashboard Route
# -----------------------------
@app.route("/")
def index():

    try:

        btc   = load_btc_data()
        fear  = load_fear_data()
        chart = create_chart(btc, fear)
        returns, stats = calculate_returns(btc, fear)
        table = returns.to_html(classes="table", index=False)

    except Exception as e:

        import traceback
        traceback.print_exc()

        chart = f"<p style='color:red'>Fehler beim Laden: {e}</p>"
        table = "<p>Tabelle nicht verfügbar</p>"
        stats = {"avg_7": "-", "avg_30": "-", "avg_90": "-"}

    return render_template(
        "index.html",
        chart=chart,
        stats=stats,
        table=table,
    )

# -----------------------------
# Server starten
# -----------------------------
if __name__ == "__main__":
    app.run(debug=True)