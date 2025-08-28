# CSV Compare: Predictions vs Actuals

Compare predicted quantities against actuals within a date window.

## Quick start

1) Install deps

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2) Run the comparison

```bash
python3 compare_predictions_actuals.py \
  --predictions examples/predictions.csv \
  --actuals examples/actual.csv \
  --window-days 14 \
  --direction both \
  --min-predicted-qty 1 \
  --output examples/comparison_report.csv
```

- predicted_qty = round((pred_p10 + pred_p50 + pred_p90) / 3)
- Matches are by (`customer_id`, `facility_id`, `item_id`) and nearest date within window.

## Output
- Prints a summary to the console
- Writes a detailed CSV to `examples/comparison_report.csv`

## One-shot command
Run everything in one go (create venv, install deps, run, and generate all reports):

```bash
python3 -m venv .venv && \
source .venv/bin/activate && \
pip install -r requirements.txt && \
python3 compare_predictions_actuals.py \
  --predictions examples/predictions.csv \
  --actuals examples/actual.csv \
  --window-days 14 \
  --direction both \
  --min-predicted-qty 1 \
  --output examples/comparison_report.csv
```

This produces:
- `examples/comparison_report.csv`: prediction-to-actual nearest matches + flags
- `examples/mismatches.csv`: only rows where quantities don’t match
- `examples/summary_by_facility.csv`: aggregated counts and match rate per customer/facility
- `examples/actuals_coverage.csv`: for each actual, whether any prediction exists within the window
- `examples/item_coverage.csv`: per-item predicted window and whether any actual fell within it

## One-shot script
Alternatively use the helper script:

```bash
bin/run-all.sh
```

Environment overrides (optional):

```bash
PREDICTIONS=examples/predictions.csv \
ACTUALS=examples/actual.csv \
WINDOW_DAYS=14 \
DIRECTION=both \
MIN_PREDICTED_QTY=1 \
OUTPUT=examples/comparison_report.csv \
bin/run-all.sh
```

## Makefile
Run everything via make (defaults point to the examples directory):

```bash
make all
```

Override inputs as needed:

```bash
make all \
  PREDICTIONS=examples/predictions.csv \
  ACTUALS=examples/actual.csv \
  WINDOW_DAYS=14 \
  DIRECTION=both \
  MIN_PREDICTED_QTY=1 \
  OUTPUT=examples/comparison_report.csv
```

Cleanup outputs or venv:

```bash
make clean     # remove generated CSVs
make clean-venv
```