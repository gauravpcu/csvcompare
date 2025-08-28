#!/usr/bin/env bash
set -euo pipefail

# One-shot runner: creates venv, installs deps, runs comparison to generate reports.

ROOT_DIR="$(cd "$(dirname "$0")"/.. && pwd)"
cd "$ROOT_DIR"

# Inputs (override via env vars)
PREDICTIONS_PATH=${PREDICTIONS:-examples/predictions.csv}
ACTUALS_PATH=${ACTUALS:-examples/actual.csv}
WINDOW_DAYS=${WINDOW_DAYS:-14}
DIRECTION=${DIRECTION:-both}
MIN_PREDICTED_QTY=${MIN_PREDICTED_QTY:-1}
OUTPUT_PATH=${OUTPUT:-examples/comparison_report.csv}

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
pip install -r requirements.txt

python3 compare_predictions_actuals.py \
  --predictions "$PREDICTIONS_PATH" \
  --actuals "$ACTUALS_PATH" \
  --window-days "$WINDOW_DAYS" \
  --direction "$DIRECTION" \
  --min-predicted-qty "$MIN_PREDICTED_QTY" \
  --output "$OUTPUT_PATH"

echo "\nAll done. Reports in examples/:"
echo "- comparison_report.csv (detailed)"
echo "- mismatches.csv"
echo "- summary_by_facility.csv"
echo "- actuals_coverage.csv"
echo "- item_coverage.csv"
