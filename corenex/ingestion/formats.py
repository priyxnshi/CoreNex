"""Tabular format readers used by source-specific adapters."""

import csv
import json

import pandas as pd


def read_table(path, format_name, *, sheet=0):
    if format_name == "csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            columns = next(reader)
            if not columns or len(set(columns)) != len(columns):
                raise ValueError("empty or duplicate CSV headers")
            rows = []
            for row in reader:
                if len(row) != len(columns):
                    raise ValueError(f"CSV line {reader.line_num} has an unexpected field count")
                rows.append(row)
        return pd.DataFrame(rows, columns=columns)
    if format_name == "excel":
        return pd.read_excel(path, sheet_name=sheet, dtype=object, keep_default_na=False)
    if format_name == "parquet":
        return pd.read_parquet(path)
    if format_name in {"json", "jsonl", "api_json", "json_object"}:
        with path.open(encoding="utf-8-sig") as stream:
            if format_name == "jsonl":
                records = [json.loads(line) for line in stream if line.strip()]
            else:
                records = json.load(stream)
                if format_name == "api_json":
                    records = records["results"]
                elif format_name == "json_object":
                    records = [records]
        if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
            raise ValueError("expected an array of record objects")
        return pd.DataFrame.from_records(records)
    raise ValueError(f"unsupported format: {format_name}")
