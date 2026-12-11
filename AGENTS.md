# Working on Countermove

Read [docs/specs/architecture.md](docs/specs/architecture.md) before changing code.

## Rules

- **The contract is `src/countermove/models.py`.** Adapters translate provider responses into `Ad`, `Creator` and `Brand`. Nothing downstream reads a provider's raw shape.
- **The core is market-agnostic.** Offers, spend bands and recommendation rules live in `src/countermove/verticals/<market>.py`. Never add e-commerce words (discount, Shopify, bundle) to the core.
- **Every number is SEEN or INFERRED.** An INFERRED number always ships with its assumption.
- **All data calls go through one client** (`treg.py`). Every call is capped (`max_cost_per_call`, `budget_usd`), tagged with the customer and logged to the `calls` ledger.
- **Tests replay saved responses** from `tests/fixtures/`. A new adapter ships with a fixture recorded via `--record` and a replay test. Redact personal emails and phone numbers in fixtures before committing.
- **No personal-account scraping in production.** Tools that need a logged-in social account (Agent Reach and similar) are for research only.
- **Copy the angle, never the ad.** Creative features never reproduce a competitor's ad, logo, or a real person's face or voice without consent.

## Commands

```bash
pip install -e ".[dev]"
pytest
countermove teardown --help
```
