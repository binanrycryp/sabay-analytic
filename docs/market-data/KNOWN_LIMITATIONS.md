# Known limitations

1. **Gold is a futures print, not spot XAU/USD.** `XAUUSD → GC=F` (COMEX front
   month). Yahoo's futures feed lags the exchange by ~10 minutes. The payload
   reports `data_status: DELAYED` with the real age; `source_max_age_ms` for
   XAUUSD is 15 min so that this delay is treated as expected, not as a fault.
   A broker-grade XAU/USD spot feed requires credentials we do not have.
2. **No consolidated FX.** EURUSD/GBPUSD are single-venue Yahoo cash quotes.
3. **SMDI streaming is not available anonymously.** The gateway rejects clients
   without a session (`gateway.py:339`, HTTP 403 on handshake). Enabling
   `SPT_SMDI_ALLOW_ANON=1` would weaken security, so it stays off. The terminal
   therefore polls; the poll is documented as the fallback path.
4. **SMDI has no adapter for XAUUSD/EURUSD/NAS100/USO.** `/market-data/candles`
   returns `409 no_provider` for these; biquote/additional providers need
   `SPT_BIQUOTE_API_KEY` (or Alpaca/Twelve Data) and a verified symbol mapping.
5. **Provider revisions.** Yahoo sometimes revises the most recent closed bar for
   a few seconds after it closes. We accept the revision when the bar is still the
   newest closed bar (integrity of the forming→closed transition) and the payload
   records `received_at` so consumers can see when the value was last updated.
6. **1m timeframe** is fetched on demand only (Yahoo caps 1m at 7 days and it is
   not warmed), so the first request after idle is a cold call.
7. **A laptop cannot be a 24/7 server.** See `OPERATIONS.md` for the power and
   supervision requirements.
