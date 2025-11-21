#!/usr/bin/env python3
"""
fetch_stock_data.py - Data Fetching Module

Contains all logic for initializing the DB, loading tickers, and
fetching/upserting data from yfinance for all Nifty tickers.
"""

from datetime import datetime, timedelta
import os
import sqlite3
import time
import logging
import pandas as pd
import yfinance as yf

# ---------------- Paths & environment-aware fallbacks ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Note: For simplicity in this environment, TICKERS_CSV is assumed local.

# --- FIX: Update path to correctly point to the /app/tickers directory with the new file name ---
# This path construction navigates from the current directory (/app/data) up one level (..)
# and into the 'tickers' directory, then looks for the correct file name.
TICKERS_CSV_RAW = os.path.join(BASE_DIR, "..", "tickers", "NIFTY_TOTAL_ALL_STOCKS.csv")
TICKERS_CSV = os.path.normpath(TICKERS_CSV_RAW)

PREFERRED_APP_DIR = "/app"
# We primarily rely on the explicit absolute paths now that the structure is fixed in Docker.
USE_APP_DIR = os.path.exists(PREFERRED_APP_DIR) and os.access(PREFERRED_APP_DIR, os.W_OK)

DB_PATH = "/shared/market_data.db"
#DB_PATH = os.path.join(PREFERRED_APP_DIR, "market_data.db") \
#    if USE_APP_DIR else os.path.join(BASE_DIR, "market_data.db")

LOG_DIR = os.path.join(PREFERRED_APP_DIR, "logs") \
    if USE_APP_DIR else os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "market_data.log")

# ---------------- Logging (Rely on app.py for configuration) ----------------
# We define the logger here but rely on app.py to configure its handlers and level.
logger = logging.getLogger("market_data_yf")

# ---------------- Utilities ----------------
def normalize_ticker(t: str) -> str:
    """Ensure .NS suffix for Nifty tickers."""
    t = str(t).strip().upper()
    if not t.endswith(".NS"):
        t = f"{t}.NS"
    return t

# ---------------- DB init ----------------
def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS stock_data (
            Date TEXT,
            Open REAL,
            High REAL,
            Low REAL,
            Close REAL,
            AdjClose REAL,
            Volume INTEGER,
            Ticker TEXT,
            PRIMARY KEY (Ticker, Date)
        )
    """)
    conn.commit()
    conn.close()

def get_last_saved_date(ticker: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT MAX(Date) FROM stock_data WHERE Ticker = ?", (ticker,))
    res = cur.fetchone()
    conn.close()
    return res[0] if res and res[0] else None

def upsert_rows(rows):
    if not rows:
        return
    conn = sqlite3.connect(DB_PATH, timeout=60)
    cur = conn.cursor()
    cur.executemany("""
        INSERT OR REPLACE INTO stock_data
        (Date, Open, High, Low, Close, AdjClose, Volume, Ticker)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, rows)
    conn.commit()
    conn.close()

# ---------------- yfinance retry wrapper ----------------
def fetch_data_retry(y_tkr, start, end, retries=3, delay=3):
    for attempt in range(1, retries + 1):
        try:
            df = yf.download(
                y_tkr,
                start=start,
                end=end,
                auto_adjust=False,
                progress=False
            )
            return df
        except Exception as e:
            logger.warning(f"{y_tkr}: attempt {attempt} failed: {e}. Retrying in {delay}s...")
            if attempt < retries:
                time.sleep(delay * (2 ** (attempt - 1))) 

    logger.error(f"{y_tkr}: All download attempts failed.")
    return None

# ---------------- Fetch & store per ticker ----------------
def fetch_and_store(exact_ticker: str):
    """Fetches data for a single ticker and stores it."""

    logger.info(f"Processing {exact_ticker}")

    last_date = get_last_saved_date(exact_ticker)
    today = datetime.today().strftime("%Y-%m-%d")

    if last_date is None:
        start_date = (datetime.today() - timedelta(days=365 * 15)).strftime("%Y-%m-%d")
        logger.info(f"{exact_ticker}: No previous data. Backfilling from {start_date}")
    else:
        try:
            dt = datetime.strptime(last_date, "%Y-%m-%d")
            start_date = (dt + timedelta(days=1)).strftime("%Y-%m-%d")
            logger.info(f"{exact_ticker}: Updating from {start_date}")
        except:
            start_date = (datetime.today() - timedelta(days=365 * 15)).strftime("%Y-%m-%d")
            logger.warning(f"{exact_ticker}: Failed to parse last_date. Doing full backfill.")

    if start_date >= today:
        logger.info(f"{exact_ticker}: Already up to date.")
        return

    # ---- Fetch (using exact ticker) ----
    df = fetch_data_retry(exact_ticker, start=start_date, end=today)

    if df is None or df.empty:
        logger.warning(f"{exact_ticker}: FINAL -> No data fetched.")
        return

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]

    df = df.reset_index()

    # detect date col
    date_cols = [c for c in df.columns if c.lower() in ["date", "datetime"]]
    if date_cols:
        df.rename(columns={date_cols[0]: "Date"}, inplace=True)
    else:
        logger.error(f"{exact_ticker}: Could not find a recognizable Date column in fetched data.")
        return

    df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df = df.dropna(subset=["Date"])

    if df.empty:
        logger.warning(f"{exact_ticker}: Empty after date parsing.")
        return

    df.sort_values("Date", inplace=True)
    df.ffill(inplace=True)
    df.bfill(inplace=True)

    rows = []
    for _, row in df.iterrows():
        adj_close = row.get("Adj Close", row.get("Close"))
        
        rows.append((
            row["Date"],
            row.get("Open"),
            row.get("High"),
            row.get("Low"),
            row.get("Close"),
            adj_close,
            int(row.get("Volume", 0)),
            exact_ticker
        ))

    upsert_rows(rows)
    logger.info(f"{exact_ticker}: Upserted {len(rows)} rows.")

# ---------------- Load tickers CSV ----------------
def load_tickers(csv):
    """Loads tickers from CSV and normalizes them."""
    if not os.path.exists(csv):
        # We now log the correct expected path, which should resolve the original issue
        raise FileNotFoundError(f"Ticker CSV not found at: {csv}. Expected path: {TICKERS_CSV}")

    df = pd.read_csv(csv)
    tickers = df.iloc[:, 0].dropna().astype(str)

    #normalized = [normalize_ticker(t) for t in tickers if str(t).strip()]
    return tickers

# ---------------- Main Execution Function ----------------
def fetch_stock_data():
    """
    Main entry point for the data fetching process, called by the scheduler (app.py).
    Initializes DB and iterates through all tickers.
    """
    logger.info("Initializing stock data database...")
    init_db()

    try:
        tickers = load_tickers(TICKERS_CSV)
        logger.info(f"Loaded {len(tickers)} tickers from CSV.")
    except Exception as e:
        logger.error(f"Ticker CSV read failed: {e}")
        return False # Indicate failure

    for t in tickers:
        try:
            fetch_and_store(t)
            time.sleep(0.5) # Gentle rate limiting
        except Exception as e:
            logger.exception(f"Error processing {t}: {e}")
            # Continue to next ticker, don't crash the whole job

    logger.info("Stock data fetching cycle completed.")
    return True # Indicate success