FROM python:3.11-slim

WORKDIR /app

# Install system dependencies (cron + supervisor)
RUN apt-get update && apt-get install -y \
    cron \
    supervisor \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY app.py .
RUN mkdir -p data
COPY data/fetch_stock_data.py data/
RUN touch data/__init__.py

RUN mkdir -p tickers
COPY tickers/NIFTY_TOTAL_ALL_STOCKS.csv tickers/

# Logs directory
RUN mkdir -p /app/logs

# Copy supervisor config
COPY supervisord.conf /etc/supervisor/conf.d/supervisord.conf

# Copy cron job file (MUST end with newline)
COPY crontab /etc/cron.d/data-fetcher-cron

RUN apt-get update && apt-get install -y \
    cron \
    supervisor \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Fix: Ensure file has correct permissions + cron can read it
RUN chmod 0644 /etc/cron.d/data-fetcher-cron \
    && echo "" >> /etc/cron.d/data-fetcher-cron \
    && crontab /etc/cron.d/data-fetcher-cron

# Supervisor already runs cron in background
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
