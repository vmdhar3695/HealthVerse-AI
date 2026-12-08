import csv
import json
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "Data_Raw"
OUTPUT_FILE = BASE_DIR / "Outputs" / "data_validation_report.json"

DATETIME_FORMATS = (
    "%d/%m/%Y %H:%M:%S",
    "%m/%d/%Y %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
)
PATIENT_TYPES = {"1", "2", "3", "4"}
NUMERIC_COLUMN_TERMS = (
    "waiting time",
    "utilization",
    "length of stay",
    "los without queues",
    "satisfaction",
    "queue count",
    "queue difference",
)
EXPECTED_NUMERIC_RANGES = {
    "waiting time": (0, 1440, "values above one day are unusual"),
    "length of stay": (0, 2880, "values above two days are unusual"),
    "los without queues": (0, 2880, "values above two days are unusual"),
    "utilization": (0, 100, "expected percentage range is 0 to 100"),
    "satisfaction": (0, 100, "expected percentage range is 0 to 100"),
    "queue count": (0, 100, "negative counts or counts above 100 are unusual"),
    "queue difference": (None, 100, "absolute differences above 100 are unusual"),
}
KNOWN_COLUMN_SUGGESTIONS = {
    "resourse used": ("Resource Used", "Likely misspelling of a shared column name"),
    "waiting time triage (min)": (
        "Waiting Time (min)",
        "Name differs from the waiting-time column used by the other datasets",
    ),
    "triage exiting time": (
        "Exiting Time",
        "Name differs from the exiting-time column used by the other datasets",
    ),
}


def _parse_number(value: str) -> tuple[float | None, str | None]:
    text = value.strip()
    if not text:
        return None, None

    if re.fullmatch(r"[+-]?\d+", text):
        try:
            return float(int(text)), None
        except ValueError:
            return None, "integer is outside the supported numeric range"

    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+)", text):
        try:
            number = float(text)
        except ValueError:
            return None, "invalid decimal number"
        return (number, None) if math.isfinite(number) else (None, "non-finite number")

    if re.fullmatch(r"[+-]?\d+,\d+", text):
        normalized = text.replace(",", ".")
        try:
            return float(normalized), "comma used as decimal separator"
        except ValueError:
            return None, "invalid comma-decimal number"

    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+", text):
        try:
            return float(text.replace(",", "")), (
                "comma-grouped number; decimal intent may be ambiguous"
            )
        except ValueError:
            return None, "invalid comma-grouped number"

    return None, "value is not in a recognized numeric format"


def _is_datetime(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    for date_format in DATETIME_FORMATS:
        try:
            datetime.strptime(text, date_format)
            return True
        except ValueError:
            continue
    return False


def _column_type(values: list[str]) -> str:
    nonempty = [value.strip() for value in values if value.strip()]
    if not nonempty:
        return "empty"
    if all(re.fullmatch(r"[+-]?\d+", value) for value in nonempty):
        return "integer"
    if all(_parse_number(value)[0] is not None for value in nonempty):
        return "numeric"
    if all(_is_datetime(value) for value in nonempty):
        return "datetime"
    if all(value.casefold() in {"yes", "no", "true", "false"} for value in nonempty):
        return "boolean"
    if any(_parse_number(value)[0] is not None for value in nonempty):
        return "mixed"
    return "text"


def _numeric_kind(column_name: str) -> str | None:
    name = column_name.casefold()
    if "patient id" in name:
        return "patient_id"
    if "patient type" in name:
        return "patient_type"
    for term in NUMERIC_COLUMN_TERMS:
        if term in name:
            return term
    return None


def _record_value_issue(
    issues: list[dict[str, Any]],
    row_number: int,
    value: str,
    reason: str,
) -> None:
    issues.append(
        {
            "row": row_number,
            "value": value,
            "reason": reason,
        }
    )


def _validate_numeric_column(
    column_name: str,
    values: list[str],
    kind: str,
) -> dict[str, Any]:
    parsed_values: list[tuple[int, float]] = []
    parse_issues: list[dict[str, Any]] = []
    format_warnings: list[dict[str, Any]] = []
    negative_values: list[dict[str, Any]] = []
    unusual_values: list[dict[str, Any]] = []
    invalid_values: list[dict[str, Any]] = []
    comma_grouped_count = 0

    for row_number, raw_value in enumerate(values, start=2):
        value = raw_value.strip()
        if not value:
            continue
        number, warning = _parse_number(value)
        if number is None:
            _record_value_issue(
                parse_issues, row_number, raw_value, warning or "not numeric"
            )
            continue
        parsed_values.append((row_number, number))
        if warning:
            _record_value_issue(format_warnings, row_number, raw_value, warning)
            if "comma-grouped" in warning:
                comma_grouped_count += 1

        if number < 0:
            _record_value_issue(
                negative_values, row_number, raw_value, "negative numeric value"
            )

        if kind == "patient_id":
            if not number.is_integer() or number <= 0:
                _record_value_issue(
                    invalid_values,
                    row_number,
                    raw_value,
                    "Patient ID must be a positive integer",
                )
            continue
        if kind == "patient_type":
            if not number.is_integer() or str(int(number)) not in PATIENT_TYPES:
                _record_value_issue(
                    invalid_values,
                    row_number,
                    raw_value,
                    "Patient Type must be one of 1, 2, 3, or 4",
                )
            continue

        bounds = EXPECTED_NUMERIC_RANGES.get(kind)
        if bounds:
            minimum, maximum, message = bounds
            unusual = (minimum is not None and number < minimum) or (
                maximum is not None
                and (
                    abs(number) > maximum
                    if kind == "queue difference"
                    else number > maximum
                )
            )
            if unusual:
                _record_value_issue(unusual_values, row_number, raw_value, message)
        elif abs(number) > 1_000_000:
            _record_value_issue(
                unusual_values,
                row_number,
                raw_value,
                "absolute numeric value exceeds 1,000,000",
            )

    numeric_values = [number for _, number in parsed_values]
    return {
        "parsed_value_count": len(parsed_values),
        "parse_issue_count": len(parse_issues),
        "parse_issues": parse_issues,
        "format_warning_count": len(format_warnings),
        "format_warnings": format_warnings,
        "comma_grouped_value_count": comma_grouped_count,
        "negative_value_count": len(negative_values),
        "negative_values": negative_values,
        "unusually_large_or_out_of_range_count": len(unusual_values),
        "unusually_large_or_out_of_range_values": unusual_values,
        "invalid_value_count": len(invalid_values),
        "invalid_values": invalid_values,
        "minimum": min(numeric_values) if numeric_values else None,
        "maximum": max(numeric_values) if numeric_values else None,
    }


def _header_issues(headers: list[str]) -> list[dict[str, str]]:
    issues = []
    seen_normalized: dict[str, str] = {}
    for original in headers:
        cleaned = original.strip()
        normalized = re.sub(r"\s+", " ", cleaned).casefold()
        if original != cleaned:
            issues.append(
                {
                    "column": original,
                    "issue": "leading or trailing whitespace",
                    "suggestion": cleaned,
                }
            )
        if normalized in seen_normalized:
            issues.append(
                {
                    "column": original,
                    "issue": "duplicate column name after trimming/case normalization",
                    "suggestion": seen_normalized[normalized],
                }
            )
        else:
            seen_normalized[normalized] = cleaned

        suggestion = KNOWN_COLUMN_SUGGESTIONS.get(normalized)
        if suggestion:
            suggested_name, reason = suggestion
            issues.append(
                {
                    "column": cleaned,
                    "issue": reason,
                    "suggestion": suggested_name,
                }
            )
    return issues


def _validate_dataset(file_path: Path) -> dict[str, Any]:
    try:
        with file_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            rows = list(csv.reader(csv_file, skipinitialspace=True))
    except (OSError, UnicodeError, csv.Error) as error:
        return {"error": f"Unable to read CSV: {error}"}

    if not rows:
        return {
            "rows": 0,
            "columns_count": 0,
            "columns": [],
            "error": "CSV is empty and has no header row",
        }

    headers = [header.strip() for header in rows[0]]
    row_errors = []
    data_rows = []
    for row_number, row in enumerate(rows[1:], start=2):
        if len(row) != len(headers):
            row_errors.append(
                {
                    "row": row_number,
                    "expected_columns": len(headers),
                    "actual_columns": len(row),
                    "values": row,
                }
            )
        normalized_row = list(row[: len(headers)])
        if len(normalized_row) < len(headers):
            normalized_row.extend([""] * (len(headers) - len(normalized_row)))
        data_rows.append(normalized_row)

    columns: dict[str, Any] = {}
    validation_issues = []
    for column_index, column_name in enumerate(headers):
        values = [row[column_index] for row in data_rows]
        missing_count = sum(not value.strip() for value in values)
        inferred_type = _column_type(values)
        column_report: dict[str, Any] = {
            "inferred_type": inferred_type,
            "row_count": len(data_rows),
            "missing_count": missing_count,
            "non_missing_count": len(data_rows) - missing_count,
        }

        lowered_name = column_name.casefold()
        if "arrival time" in lowered_name or "exiting time" in lowered_name:
            valid_rows = []
            invalid_rows = []
            for row_number, value in enumerate(values, start=2):
                if not value.strip():
                    continue
                if _is_datetime(value):
                    valid_rows.append(row_number)
                else:
                    invalid_rows.append({"row": row_number, "value": value})
            column_report["datetime_validation"] = {
                "checked_values": len(valid_rows) + len(invalid_rows),
                "valid_count": len(valid_rows),
                "invalid_count": len(invalid_rows),
                "invalid_values": invalid_rows,
                "accepted_formats": list(DATETIME_FORMATS),
            }
            if invalid_rows:
                validation_issues.append(
                    f"{column_name}: {len(invalid_rows)} invalid datetime value(s)"
                )

        numeric_kind = _numeric_kind(column_name)
        if numeric_kind:
            numeric_report = _validate_numeric_column(
                column_name, values, numeric_kind
            )
            column_report["numeric_validation"] = numeric_report
            for issue_key, label in (
                ("parse_issue_count", "unparseable numeric value(s)"),
                ("format_warning_count", "numeric format warning(s)"),
                ("negative_value_count", "negative value(s)"),
                (
                    "unusually_large_or_out_of_range_count",
                    "unusually large or out-of-range value(s)",
                ),
                ("invalid_value_count", "invalid value(s)"),
            ):
                if numeric_report[issue_key]:
                    validation_issues.append(
                        f"{column_name}: {numeric_report[issue_key]} {label}"
                    )

        if lowered_name == "patient id":
            column_report["distinct_nonempty_values"] = len(
                {value.strip() for value in values if value.strip()}
            )
        if lowered_name == "patient type":
            column_report["observed_values"] = dict(
                Counter(value.strip() for value in values if value.strip())
            )

        columns[column_name] = column_report

    name_issues = _header_issues(rows[0])
    if name_issues:
        validation_issues.append(f"{len(name_issues)} column-name issue(s)")
    if row_errors:
        validation_issues.append(f"{len(row_errors)} row width mismatch(es)")

    return {
        "rows": len(data_rows),
        "columns_count": len(headers),
        "columns": headers,
        "column_validation": columns,
        "column_name_issues": name_issues,
        "malformed_row_count": len(row_errors),
        "malformed_rows": row_errors,
        "validation_issues": validation_issues,
        "file_size_bytes": file_path.stat().st_size,
    }


def validate_all() -> dict[str, Any]:
    if not RAW_DIR.is_dir():
        raise FileNotFoundError(f"Raw data directory does not exist: {RAW_DIR}")

    csv_files = sorted(RAW_DIR.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in: {RAW_DIR}")

    report = {
        "datasets": {
            file_path.name: _validate_dataset(file_path) for file_path in csv_files
        },
        "dataset_count": len(csv_files),
        "validation_scope": (
            "Read-only data type and value validation; no source rows are changed."
        ),
    }
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_FILE.open("w", encoding="utf-8") as report_file:
        json.dump(report, report_file, ensure_ascii=False, indent=2)
    return report


def _print_summary(report: dict[str, Any]) -> None:
    print(f"Data validation report: {OUTPUT_FILE}")
    for filename, dataset in report["datasets"].items():
        print(
            f"\n{filename}: {dataset.get('rows', 0)} rows, "
            f"{dataset.get('columns_count', 0)} columns"
        )
        if "error" in dataset:
            print(f"  ERROR: {dataset['error']}")
            continue
        print("  Column types:")
        for column_name, details in dataset["column_validation"].items():
            print(
                f"    {column_name}: {details['inferred_type']} "
                f"({details['missing_count']} missing)"
            )
        if dataset["validation_issues"]:
            print("  Potential issues for manual review:")
            for issue in dataset["validation_issues"]:
                print(f"    - {issue}")
            for issue in dataset["column_name_issues"]:
                print(
                    f"    - Column '{issue['column']}': {issue['issue']}; "
                    f"suggestion: '{issue['suggestion']}'"
                )
        else:
            print("  No potential issues detected by configured checks.")


if __name__ == "__main__":
    _print_summary(validate_all())
