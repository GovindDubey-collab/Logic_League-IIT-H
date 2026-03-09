from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
from pypdf import PdfReader


@dataclass
class DocumentSummary:
    name: str
    file_type: str
    rows: int = 0
    text_chars: int = 0
    excerpt: str = ""
    parse_errors: list[str] = field(default_factory=list)


def classify_file(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return "pdf"
    if lower.endswith(".csv"):
        return "csv"
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        return "excel"
    if lower.endswith(".txt"):
        return "txt"
    return "other"


def extract_pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    chunks: list[str] = []
    for page in reader.pages:
        chunks.append(page.extract_text() or "")
    return "\n".join(chunks).strip()


def read_tabular_file(file_type: str, data: bytes) -> pd.DataFrame:
    if file_type == "csv":
        try:
            return pd.read_csv(io.BytesIO(data))
        except UnicodeDecodeError:
            return pd.read_csv(io.BytesIO(data), encoding="latin-1")
    if file_type == "excel":
        return pd.read_excel(io.BytesIO(data), engine="openpyxl")
    raise ValueError(f"Unsupported tabular file type: {file_type}")


def parse_uploaded_documents(uploaded_files: list[Any]) -> tuple[list[DocumentSummary], dict[str, pd.DataFrame], str]:
    summaries: list[DocumentSummary] = []
    tables: dict[str, pd.DataFrame] = {}
    text_blobs: list[str] = []

    for uploaded in uploaded_files:
        name = uploaded.name
        file_type = classify_file(name)
        data = uploaded.getvalue()

        summary = DocumentSummary(name=name, file_type=file_type)
        try:
            if file_type == "pdf":
                text = extract_pdf_text(data)
                summary.text_chars = len(text)
                summary.excerpt = text[:380]
                text_blobs.append(text)
            elif file_type in {"csv", "excel"}:
                table = read_tabular_file(file_type, data)
                tables[name] = table
                summary.rows = len(table.index)
                summary.excerpt = ", ".join([str(c) for c in table.columns[:8]])
            elif file_type == "txt":
                text = data.decode("utf-8", errors="ignore")
                summary.text_chars = len(text)
                summary.excerpt = text[:380]
                text_blobs.append(text)
            else:
                summary.parse_errors.append("Unsupported file type for extraction.")
        except Exception as exc:  # pragma: no cover - defensive for hackathon input variance
            summary.parse_errors.append(str(exc))

        summaries.append(summary)

    return summaries, tables, "\n".join(text_blobs)


def _first_numeric_column(df: pd.DataFrame, keywords: list[str]) -> str | None:
    for keyword in keywords:
        for col in df.columns:
            if keyword in str(col).lower():
                return str(col)
    numeric_cols = [str(c) for c in df.select_dtypes(include=["number"]).columns]
    return numeric_cols[0] if numeric_cols else None


def _estimate_gst_revenue(df: pd.DataFrame) -> float | None:
    col = _first_numeric_column(df, ["taxable", "turnover", "invoice", "sales", "amount", "value"])
    if not col:
        return None
    numeric = pd.to_numeric(df[col], errors="coerce").dropna()
    if numeric.empty:
        return None
    return float(numeric.sum())


def _estimate_bank_inflow(df: pd.DataFrame) -> float | None:
    credit_col = _first_numeric_column(df, ["credit", "deposit", "cr"])
    amount_col = _first_numeric_column(df, ["amount", "txn", "value"])

    if credit_col:
        numeric = pd.to_numeric(df[credit_col], errors="coerce").dropna()
        if not numeric.empty:
            return float(numeric.sum())

    if amount_col:
        numeric = pd.to_numeric(df[amount_col], errors="coerce").dropna()
        if not numeric.empty:
            return float(numeric[numeric > 0].sum())

    return None


def _estimate_itc_value(df: pd.DataFrame) -> float | None:
    col = _first_numeric_column(
        df,
        [
            "eligible itc",
            "itc available",
            "input tax credit",
            "itc claimed",
            "itc",
            "credit",
            "amount",
            "value",
        ],
    )
    if not col:
        return None
    numeric = pd.to_numeric(df[col], errors="coerce").dropna()
    if numeric.empty:
        return None
    return float(numeric.sum())


def _detect_repeating_amounts(df: pd.DataFrame) -> bool:
    col = _first_numeric_column(df, ["amount", "txn", "value", "credit", "debit"])
    if not col:
        return False
    numeric = pd.to_numeric(df[col], errors="coerce").dropna().round(2)
    if len(numeric) < 12:
        return False
    repeats = numeric.value_counts()
    return bool((repeats >= 5).any())


def _count_keywords(text: str, keywords: list[str]) -> int:
    hits = 0
    low = text.lower()
    for keyword in keywords:
        hits += len(re.findall(rf"\b{re.escape(keyword.lower())}\b", low))
    return hits


def synthesize_signals(tables: dict[str, pd.DataFrame], combined_text: str) -> dict[str, Any]:
    signals: dict[str, Any] = {
        "gst_revenue_estimate": None,
        "bank_inflow_estimate": None,
        "gst_bank_gap_ratio": None,
        "gstr2a_itc_estimate": None,
        "gstr3b_itc_claimed_estimate": None,
        "gstr_2a_3b_gap_ratio": None,
        "gstr_2a_3b_mismatch_flag": False,
        "gstr_2a_3b_comment": "No GSTR-2A and GSTR-3B pair detected.",
        "possible_circular_trading": False,
        "high_risk_keyword_hits": 0,
        "medium_risk_keyword_hits": 0,
        "table_count": len(tables),
    }

    gst_sum = 0.0
    bank_sum = 0.0
    gstr2a_sum = 0.0
    gstr3b_sum = 0.0
    has_gst = False
    has_bank = False
    has_gstr2a = False
    has_gstr3b = False

    for filename, table in tables.items():
        lower = filename.lower()
        if "gst" in lower or "gstr" in lower:
            gst_value = _estimate_gst_revenue(table)
            if gst_value:
                gst_sum += gst_value
                has_gst = True
        if ("gstr" in lower or "gst" in lower) and "2a" in lower:
            itc_2a = _estimate_itc_value(table)
            if itc_2a is not None:
                gstr2a_sum += itc_2a
                has_gstr2a = True
        if ("gstr" in lower or "gst" in lower) and "3b" in lower:
            itc_3b = _estimate_itc_value(table)
            if itc_3b is not None:
                gstr3b_sum += itc_3b
                has_gstr3b = True
        if "bank" in lower or "statement" in lower:
            bank_value = _estimate_bank_inflow(table)
            if bank_value:
                bank_sum += bank_value
                has_bank = True
            if _detect_repeating_amounts(table):
                signals["possible_circular_trading"] = True

    if has_gst:
        signals["gst_revenue_estimate"] = gst_sum
    if has_bank:
        signals["bank_inflow_estimate"] = bank_sum

    if has_gst and has_bank and max(gst_sum, bank_sum) > 0:
        gap = abs(gst_sum - bank_sum) / max(gst_sum, bank_sum)
        signals["gst_bank_gap_ratio"] = round(float(gap), 4)

    if has_gstr2a:
        signals["gstr2a_itc_estimate"] = round(float(gstr2a_sum), 2)
    if has_gstr3b:
        signals["gstr3b_itc_claimed_estimate"] = round(float(gstr3b_sum), 2)

    if has_gstr2a and has_gstr3b and max(gstr2a_sum, gstr3b_sum) > 0:
        gstr_gap = abs(gstr2a_sum - gstr3b_sum) / max(gstr2a_sum, gstr3b_sum)
        signals["gstr_2a_3b_gap_ratio"] = round(float(gstr_gap), 4)
        if gstr_gap > 0.15:
            signals["gstr_2a_3b_mismatch_flag"] = True
            signals["gstr_2a_3b_comment"] = (
                "Potential ITC mismatch: GSTR-2A and GSTR-3B differ beyond 15% threshold."
            )
        else:
            signals["gstr_2a_3b_comment"] = "GSTR-2A vs GSTR-3B ITC appears broadly aligned."

    high_keywords = [
        "default",
        "insolvency",
        "npa",
        "fraud",
        "liquidation",
        "wilful",
        "bankruptcy",
    ]
    medium_keywords = [
        "litigation",
        "penalty",
        "tax demand",
        "delay",
        "show cause",
        "e-courts",
        "dispute",
    ]

    signals["high_risk_keyword_hits"] = _count_keywords(combined_text, high_keywords)
    signals["medium_risk_keyword_hits"] = _count_keywords(combined_text, medium_keywords)
    return signals
