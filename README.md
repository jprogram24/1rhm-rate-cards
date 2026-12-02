# 1rhm-rate-cards
## LendingTree daily rate cards
- Jesse adds a row to the "LT Daily Rates" Google Sheet (Claude Projects folder) whenever rates change; the newest complete row wins.
- `.github/workflows/lt-rate-cards.yml` runs every 15 min, 5 AM-9 PM Arizona. `kit/lt_update.py` renders consumer cards for the LendingTree LOs (`kit/lt_config.json`) into `cards/lt/` and points the GHL custom values "LT Rate Card - <LO>" at them, using the `GHL_TOKEN` repo secret.
- If the newest row's Effective Date is in the past (except Sat/Sun after a Friday row), or the numbers fail the sanity checks, every LO gets `cards/lt/fallback_<lo>.jpg` (no rates).
