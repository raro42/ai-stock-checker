"""Gate roles — avoid stacking redundant market-context filters (review A14)."""

# Regime (SPY SMA200 / BTC SMA50): absolute market posture — risk-on vs risk-off.
# RS (asset vs SPY/BTC over ~63d): relative strength vs the same benchmarks.
# Equity RS is one SPY ladder for US + Xetra .DE (cross-market; xang1234 #853
# — do not read .DE vs SPY as same-market RS ranking). Crypto RS stays vs
# BTCUSDT·BN (Params speak RS≥SPY×/BTC so equity labeling cannot hide the
# crypto ladder — xang1234 #856 market-aware).
# They overlap in "don't buy weakness" spirit but answer different questions:
#   - Regime: is the *benchmark* itself in an uptrend?
#   - RS: is *this name* at least keeping up with the benchmark?
# Keep both for now; prefer turning RS off first if the book starves (Ops toggle).
# Do not add a third market-context gate until promote A/B is measured.

REGIME_ROLE = "benchmark trend (absolute)"
RS_ROLE = "name vs benchmark (relative)"
BREADTH_ROLE = "scan-list A/D (local, not full universe)"
