PREDICTIONS ?= examples/predictions.csv
ACTUALS ?= examples/actual.csv
WINDOW_DAYS ?= 14
DIRECTION ?= both
MIN_PREDICTED_QTY ?= 1
OUTPUT ?= examples/comparison_report.csv

VENV := .venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: all venv install run clean clean-venv

all: run

venv:
	@test -d $(VENV) || python3 -m venv $(VENV)

install: venv
	$(PIP) install -r requirements.txt

run: install
	$(PYTHON) compare_predictions_actuals.py \
	  --predictions $(PREDICTIONS) \
	  --actuals $(ACTUALS) \
	  --window-days $(WINDOW_DAYS) \
	  --direction $(DIRECTION) \
	  --min-predicted-qty $(MIN_PREDICTED_QTY) \
	  --output $(OUTPUT)

clean:
	rm -f examples/comparison_report.csv \
	      examples/mismatches.csv \
	      examples/summary_by_facility.csv \
	      examples/actuals_coverage.csv \
	      examples/item_coverage.csv

clean-venv:
	rm -rf $(VENV)
