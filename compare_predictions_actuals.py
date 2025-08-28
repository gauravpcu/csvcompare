import argparse
from pathlib import Path

import pandas as pd


def load_data(predictions_path: Path, actuals_path: Path):
    preds = pd.read_csv(predictions_path, parse_dates=["date"], dtype={
        "customer_id": str,
        "facility_id": str,
        "item_id": str,
    })

    # Validate expected columns
    expected_pred_cols = {"customer_id", "facility_id", "item_id", "date", "pred_p10", "pred_p50", "pred_p90"}
    missing_pred = expected_pred_cols - set(preds.columns)
    if missing_pred:
        raise ValueError(f"Missing prediction columns: {sorted(missing_pred)}")

    # Rename date column to prediction_date
    preds = preds.rename(columns={"date": "prediction_date"})
    # Compute predicted quantity as pred_p50 rounded to nearest integer
    preds["predicted_qty"] = preds["pred_p50"].round().astype(int)

    acts = pd.read_csv(actuals_path, parse_dates=["timestamp"], dtype={
        "customer_id": str,
        "facility_id": str,
        "item_id": str,
    })

    expected_act_cols = {"customer_id", "facility_id", "item_id", "timestamp", "target_value"}
    missing_act = expected_act_cols - set(acts.columns)
    if missing_act:
        raise ValueError(f"Missing actual columns: {sorted(missing_act)}")

    # Rename timestamp to actual_date, target_value to actual_value
    acts = acts.rename(columns={"timestamp": "actual_date", "target_value": "actual_value"})

    return preds, acts


def compare(preds: pd.DataFrame, acts: pd.DataFrame, window_days: int) -> pd.DataFrame:
    keys = ["customer_id", "facility_id", "item_id"]

    # Prepare sorted copies
    preds_sorted = preds.sort_values(keys + ["prediction_date"]).reset_index(drop=True)
    acts_sorted = acts.sort_values(keys + ["actual_date"]).reset_index(drop=True)

    # Build an index for actuals by key tuple for quick lookup
    acts_groups = {k: g.sort_values("actual_date").reset_index(drop=True) for k, g in acts_sorted.groupby(keys, sort=False)}

    merged_parts = []
    for k_vals, gpred in preds_sorted.groupby(keys, sort=False):
        gpred_local = gpred.sort_values("prediction_date").reset_index(drop=True)
        gact_local = acts_groups.get(k_vals)
        if gact_local is None or gact_local.empty:
            g = gpred_local.copy()
            g["actual_date"] = pd.NaT
            g["actual_value"] = pd.NA
        else:
            g = pd.merge_asof(
                gpred_local,
                gact_local,
                left_on="prediction_date",
                right_on="actual_date",
                direction="nearest",
                tolerance=pd.Timedelta(days=window_days),
                suffixes=("", "_act"),
            )
        merged_parts.append(g)

    merged = pd.concat(merged_parts, ignore_index=True)

    # Flags and deltas
    merged["has_actual_within_window"] = merged["actual_date"].notna()
    merged["date_diff_days"] = (merged["prediction_date"] - merged["actual_date"]).abs().dt.days
    merged["qty_match"] = merged["has_actual_within_window"] & (
        merged["predicted_qty"].astype("Int64") == merged["actual_value"].astype("Int64")
    )

    # Keep the most relevant columns upfront
    front_cols = keys + [
        "prediction_date",
        "actual_date",
        "date_diff_days",
        "pred_p10",
        "pred_p50",
        "pred_p90",
        "predicted_qty",
        "actual_value",
        "has_actual_within_window",
        "qty_match",
    ]
    final_cols = [c for c in front_cols if c in merged.columns] + [
        c for c in merged.columns if c not in front_cols
    ]
    return merged[final_cols]


def print_summary(df: pd.DataFrame, window_days: int):
    total_preds = len(df)
    with_actual = int(df["has_actual_within_window"].sum())
    qty_matches = int(df["qty_match"].sum())

    print("Summary")
    print("-" * 40)
    print(f"Predictions total: {total_preds}")
    print(f"With actual within {window_days} days: {with_actual} ({with_actual / total_preds:.1%})")
    if with_actual:
        print(f"Quantity matches among matched: {qty_matches} ({qty_matches / with_actual:.1%})")
    else:
        print("Quantity matches among matched: 0 (n/a)")


def compute_actuals_coverage(
    preds: pd.DataFrame,
    acts: pd.DataFrame,
    window_days: int,
    direction: str = "both",
    min_predicted_qty: int = 1,
) -> pd.DataFrame:
    keys = ["customer_id", "facility_id", "item_id"]

    # Filter predictions by minimum predicted qty and sort
    preds_f = preds[preds["predicted_qty"] >= min_predicted_qty].copy()
    preds_f = preds_f.sort_values(keys + ["prediction_date"]).reset_index(drop=True)

    acts_sorted = acts.sort_values(keys + ["actual_date"]).reset_index(drop=True)

    # Grouped dictionaries for quick lookup
    pred_groups = {k: g.sort_values("prediction_date").reset_index(drop=True) for k, g in preds_f.groupby(keys, sort=False)}

    if direction == "both":
        asof_dir = "nearest"
    elif direction == "backward":
        asof_dir = "backward"
    elif direction == "forward":
        asof_dir = "forward"
    else:
        raise ValueError("direction must be one of: both, backward, forward")

    parts = []
    for k_vals, gact in acts_sorted.groupby(keys, sort=False):
        gpred = pred_groups.get(k_vals)
        if gpred is None or gpred.empty:
            g = gact.copy()
            g["nearest_pred_date"] = pd.NaT
            g["nearest_pred_qty"] = pd.NA
        else:
            g = pd.merge_asof(
                gact.sort_values("actual_date").reset_index(drop=True),
                gpred[["prediction_date", "predicted_qty"]].rename(columns={"prediction_date": "nearest_pred_date", "predicted_qty": "nearest_pred_qty"}),
                left_on="actual_date",
                right_on="nearest_pred_date",
                direction=asof_dir,
                tolerance=pd.Timedelta(days=window_days),
            )
        parts.append(g)

    cov = pd.concat(parts, ignore_index=True)
    cov["has_prediction_within_window"] = cov["nearest_pred_date"].notna()
    cov["date_diff_days"] = (cov["actual_date"] - cov["nearest_pred_date"]).abs().dt.days
    return cov


def compute_item_window_coverage(
    preds: pd.DataFrame,
    acts: pd.DataFrame,
    min_predicted_qty: int = 1,
) -> pd.DataFrame:
    keys = ["customer_id", "facility_id", "item_id"]

    # Define the prediction window per item from predictions that meet minimum qty
    preds_f = preds[preds["predicted_qty"] >= min_predicted_qty].copy()
    pred_windows = (
        preds_f.groupby(keys, as_index=False)
        .agg(pred_start=("prediction_date", "min"), pred_end=("prediction_date", "max"), pred_days=("prediction_date", "nunique"))
    )

    # Join actuals and compute whether each actual falls into its item's prediction window
    acts_joined = acts.merge(pred_windows, on=keys, how="left")
    in_window = (acts_joined["actual_date"] >= acts_joined["pred_start"]) & (
        acts_joined["actual_date"] <= acts_joined["pred_end"]
    )
    acts_joined["in_pred_window"] = in_window.fillna(False)

    # Aggregate per item: how many actual days fall in window, and first/last such dates
    agg = (
        acts_joined[acts_joined["in_pred_window"]]
        .groupby(keys, as_index=False)
        .agg(
            actual_days_within=("actual_date", lambda s: s.dt.normalize().nunique()),
            first_actual_within=("actual_date", "min"),
            last_actual_within=("actual_date", "max"),
        )
    )

    item_cov = pred_windows.merge(agg, on=keys, how="left")
    item_cov["actual_days_within"] = item_cov["actual_days_within"].fillna(0).astype(int)
    item_cov["covered"] = item_cov["actual_days_within"] > 0
    return item_cov


def main():
    parser = argparse.ArgumentParser(description="Compare prediction CSV vs actual CSV with a date window and quantity match check.")
    parser.add_argument(
        "--predictions",
        type=Path,
        default=Path("examples/predictions.csv"),
        help="Path to predictions CSV (default: examples/predictions.csv)",
    )
    parser.add_argument(
        "--actuals",
        type=Path,
        default=Path("examples/actual.csv"),
        help="Path to actuals CSV (default: examples/actual.csv)",
    )
    parser.add_argument(
        "--window-days",
        type=int,
        default=14,
        help="Date window in days for matching predictions to actuals (default: 14)",
    )
    parser.add_argument(
        "--direction",
        choices=["both", "backward", "forward"],
        default="both",
        help="Window direction relative to actual dates for coverage (nearest/both, only backward, or only forward). Default both.",
    )
    parser.add_argument(
        "--min-predicted-qty",
        type=int,
        default=1,
        help="Minimum rounded predicted quantity to count as 'predicted to order' in coverage (default: 1)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("examples/comparison_report.csv"),
        help="Path to write detailed comparison CSV (default: examples/comparison_report.csv)",
    )

    args = parser.parse_args()

    preds, acts = load_data(args.predictions, args.actuals)
    result = compare(preds, acts, args.window_days)

    # Save detailed report
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False)

    # Derive and save mismatches (only where an actual exists but quantity differs)
    mismatches = result[result["has_actual_within_window"] & (~result["qty_match"])].copy()
    mismatches_path = args.output.parent / "mismatches.csv"
    mismatches.to_csv(mismatches_path, index=False)

    # Summary by customer + facility
    summary = (
        result.assign(
            with_actual=result["has_actual_within_window"].astype(int),
            qty_match_int=result["qty_match"].astype(int),
        )
        .groupby(["customer_id", "facility_id"], dropna=False)
        .agg(
            total_preds=("predicted_qty", "size"),
            with_actual=("with_actual", "sum"),
            qty_matches=("qty_match_int", "sum"),
        )
        .reset_index()
    )
    summary["match_rate"] = (summary["qty_matches"] / summary["with_actual"]).fillna(0.0)
    summary_path = args.output.parent / "summary_by_facility.csv"
    summary.to_csv(summary_path, index=False)

    # Print summary to console
    print_summary(result, args.window_days)
    print(f"\nDetailed report written to: {args.output}")
    print(f"Mismatches written to: {mismatches_path} (rows: {len(mismatches)})")
    print(f"Summary by facility written to: {summary_path} (rows: {len(summary)})")

    # Actuals-side coverage: was an order predicted within window?
    coverage = compute_actuals_coverage(
        preds=preds,
        acts=acts,
        window_days=args.window_days,
        direction=args.direction,
        min_predicted_qty=args.min_predicted_qty,
    )
    coverage_path = args.output.parent / "actuals_coverage.csv"
    coverage.to_csv(coverage_path, index=False)

    total_acts = len(coverage)
    covered = int(coverage["has_prediction_within_window"].sum())
    print("\nActuals coverage")
    print("-" * 40)
    print(f"Actual rows: {total_acts}")
    print(f"Covered within {args.window_days} days ({args.direction}): {covered} ({covered / total_acts:.1%})")
    print(f"Coverage details written to: {coverage_path}")

    # Per-item predicted window coverage
    item_cov = compute_item_window_coverage(
        preds=preds,
        acts=acts,
        min_predicted_qty=args.min_predicted_qty,
    )
    item_cov_path = args.output.parent / "item_coverage.csv"
    item_cov.to_csv(item_cov_path, index=False)
    covered_items = int(item_cov["covered"].sum())
    print("\nItem window coverage")
    print("-" * 40)
    print(f"Items with any predicted window: {len(item_cov)}")
    print(f"Items with >=1 actual day in window: {covered_items} ({covered_items / len(item_cov):.1%})")
    print(f"Item coverage written to: {item_cov_path}")


if __name__ == "__main__":
    main()
