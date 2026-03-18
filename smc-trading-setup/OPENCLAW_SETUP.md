# OpenClaw VPS Setup Checkpoint

**Purpose:** Instructions for OpenClaw agent to configure the SMC Trading Setup on the Hostinger VPS.

---

## Step 1: Environment Configuration

The `.env` file must be created manually on the VPS. **Never commit `.env` to git.**

```bash
# On the VPS, navigate to the project directory
cd /path/to/smc-trading-setup

# Copy the template
cp .env.example .env

# Edit with the actual credentials (provided by the human)
nano .env
```

### Required Variables

| Variable | What to fill in | Where to get it |
|---|---|---|
| `DHAN_CLIENT_ID` | Your DhanHQ client ID | DhanHQ dashboard → API credentials |
| `DHAN_ACCESS_TOKEN` | Your DhanHQ access token | DhanHQ dashboard → API credentials |
| `SUPABASE_URL` | `https://your-project.supabase.co` | Supabase dashboard → Settings → API |
| `SUPABASE_KEY` | Service role key (starts with `eyJ...`) | Supabase dashboard → Settings → API → service_role |
| `LOG_LEVEL` | `INFO` (default) or `DEBUG` for troubleshooting | Set as needed |

> [!CAUTION]
> The `SUPABASE_KEY` must be the **service_role** key (not the anon key).
> The service_role key bypasses Row Level Security and is needed for write operations.

---

## Step 2: Python Environment Setup

```bash
# Ensure Python 3.11+ is installed
python3 --version

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

---

## Step 3: Supabase Table Setup

Run these SQL statements in the Supabase SQL Editor (Dashboard → SQL Editor → New Query):

```sql
-- OHLCV Candle Cache
CREATE TABLE IF NOT EXISTS ohlc_candles (
    id BIGSERIAL PRIMARY KEY,
    security_id TEXT NOT NULL,
    interval TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    open DOUBLE PRECISION NOT NULL,
    high DOUBLE PRECISION NOT NULL,
    low DOUBLE PRECISION NOT NULL,
    close DOUBLE PRECISION NOT NULL,
    volume BIGINT NOT NULL DEFAULT 0,
    UNIQUE (security_id, interval, timestamp)
);

-- Index for fast lookups
CREATE INDEX IF NOT EXISTS idx_candles_lookup
    ON ohlc_candles (security_id, interval, timestamp DESC);

-- Trade Signals
CREATE TABLE IF NOT EXISTS trade_signals (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    direction TEXT NOT NULL,
    entry DOUBLE PRECISION NOT NULL,
    stop_loss DOUBLE PRECISION NOT NULL,
    tp1 DOUBLE PRECISION NOT NULL,
    tp2 DOUBLE PRECISION NOT NULL,
    tp3 DOUBLE PRECISION NOT NULL,
    risk_reward DOUBLE PRECISION NOT NULL,
    score INTEGER NOT NULL,
    instrument TEXT NOT NULL DEFAULT 'NIFTY 50',
    tf_pair TEXT NOT NULL DEFAULT '60m→5m',
    status TEXT NOT NULL DEFAULT 'pending',
    timestamp TIMESTAMPTZ NOT NULL,
    htf_fvg_top DOUBLE PRECISION,
    htf_fvg_bottom DOUBLE PRECISION,
    htf_fvg_direction TEXT,
    ltf_trigger_type TEXT,
    ltf_trigger_direction TEXT,
    ltf_trigger_level DOUBLE PRECISION,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Index for OpenClaw to read latest signals
CREATE INDEX IF NOT EXISTS idx_signals_latest
    ON trade_signals (timestamp DESC, status);

-- Active FVG Zones (optional, for state persistence across restarts)
CREATE TABLE IF NOT EXISTS fvg_zones (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    direction TEXT NOT NULL,
    top DOUBLE PRECISION NOT NULL,
    bottom DOUBLE PRECISION NOT NULL,
    midpoint DOUBLE PRECISION NOT NULL,
    score INTEGER NOT NULL DEFAULT 0,
    used BOOLEAN DEFAULT FALSE,
    filled BOOLEAN DEFAULT FALSE,
    timestamp TIMESTAMPTZ NOT NULL,
    security_id TEXT NOT NULL,
    interval TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

---

## Step 4: Run the Live Scanner

```bash
# Activate venv
source venv/bin/activate

# Run in foreground (for testing)
python -m src.runner.live

# Or run in background with screen/tmux
screen -S fvg
python -m src.runner.live
# Detach: Ctrl+A, D
# Reattach: screen -r fvg
```

### Optional: systemd Service (for auto-restart)

```bash
sudo nano /etc/systemd/system/fvg-scanner.service
```

```ini
[Unit]
Description=SMC Trading Signal Scanner
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/smc-trading-setup
ExecStart=/path/to/smc-trading-setup/venv/bin/python -m src.runner.live
Restart=always
RestartSec=30
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable fvg-scanner
sudo systemctl start fvg-scanner

# Check status
sudo systemctl status fvg-scanner
journalctl -u fvg-scanner -f
```

---

## Step 5: OpenClaw Discord Integration

OpenClaw should read signals from either:

1. **Supabase table** `trade_signals` — query for `status = 'pending'`
2. **JSON file** at `data/signals.json` — new signals appended on each scan

### Supabase Query for OpenClaw

```sql
SELECT * FROM trade_signals
WHERE status = 'pending'
ORDER BY timestamp DESC
LIMIT 5;
```

### After sending to Discord, update status:

```sql
UPDATE trade_signals
SET status = 'active'
WHERE id = '<signal_id>';
```

---

## Troubleshooting

| Issue | Solution |
|---|---|
| `ModuleNotFoundError` | Activate venv: `source venv/bin/activate` |
| `ValueError: DhanHQ credentials missing` | Check `.env` has `DHAN_CLIENT_ID` and `DHAN_ACCESS_TOKEN` |
| `ValueError: Supabase credentials missing` | Check `.env` has `SUPABASE_URL` and `SUPABASE_KEY` |
| Scanner stops after market close | Normal — it sleeps until next trading day |
| No signals generated | Check `LOG_LEVEL=DEBUG` in `.env` for detailed logs |
