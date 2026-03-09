from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from prototype.research import ResearchFinding, SECTOR_BASE_RISK


WEIGHTS = {
    "financial_strength": 30,
    "cashflow_consistency": 20,
    "compliance": 15,
    "litigation_promoter": 20,
    "sector_outlook": 10,
    "primary_due_diligence": 5,
}


@dataclass
class ScoreResult:
    total_score: float
    component_scores: dict[str, float]
    decision: str
    suggested_limit_inr: float
    suggested_interest_rate: float
    risk_premium: float
    key_reasons: list[str] = field(default_factory=list)


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _severity_count(findings: list[ResearchFinding], severity: str) -> int:
    return sum(1 for f in findings if f.severity == severity)


def _due_diligence_adjustment(note: str) -> tuple[float, list[str]]:
    low = note.lower()
    adjustment = 0.0
    reasons: list[str] = []

    if any(k in low for k in ["40% capacity", "low capacity", "stressed", "shutdown", "idle"]):
        adjustment -= 3.0
        reasons.append("Primary due diligence indicates operational stress.")
    if any(k in low for k in ["strong order book", "timely payment", "healthy pipeline", "expansion"]):
        adjustment += 2.0
        reasons.append("Primary due diligence indicates positive operating momentum.")

    return _clamp(adjustment, -5.0, 5.0), reasons


def score_application(
    company_name: str,
    sector: str,
    signals: dict[str, Any],
    findings: list[ResearchFinding],
    due_diligence_note: str,
) -> ScoreResult:
    component = dict(WEIGHTS)
    reasons: list[str] = []

    high_hits = int(signals.get("high_risk_keyword_hits") or 0)
    med_hits = int(signals.get("medium_risk_keyword_hits") or 0)
    gap_ratio = signals.get("gst_bank_gap_ratio")
    gstr_gap_ratio = signals.get("gstr_2a_3b_gap_ratio")
    gstr_mismatch = bool(signals.get("gstr_2a_3b_mismatch_flag"))
    possible_circular = bool(signals.get("possible_circular_trading"))

    # Financial strength: reward presence of usable tables, penalize severe negative text markers.
    table_count = int(signals.get("table_count") or 0)
    if table_count == 0:
        component["financial_strength"] -= 10
        reasons.append("No structured financial tables detected.")
    elif table_count == 1:
        component["financial_strength"] -= 4
    if high_hits >= 3:
        component["financial_strength"] -= 8
        reasons.append("Multiple severe risk keywords found in documents.")
    elif high_hits > 0:
        component["financial_strength"] -= 4

    # Cashflow consistency: GST vs bank reconciliation and circular trading heuristic.
    if gap_ratio is None:
        component["cashflow_consistency"] -= 6
        reasons.append("Insufficient GST-bank linkage to assess consistency.")
    else:
        if gap_ratio > 0.35:
            component["cashflow_consistency"] -= 12
            reasons.append("Large GST vs bank inflow mismatch.")
        elif gap_ratio > 0.2:
            component["cashflow_consistency"] -= 7
            reasons.append("Moderate GST vs bank inflow mismatch.")
    if possible_circular:
        component["cashflow_consistency"] -= 5
        reasons.append("Potential circular trading pattern from repeated transaction amounts.")
    if gstr_gap_ratio is not None and gstr_gap_ratio > 0.15:
        component["cashflow_consistency"] -= 4
        reasons.append("GSTR-2A vs 3B variance indicates potential ITC inconsistency.")

    # Compliance.
    if high_hits > 0:
        component["compliance"] -= min(10, high_hits * 2)
    if med_hits > 0:
        component["compliance"] -= min(5, med_hits)
    if gstr_mismatch:
        component["compliance"] -= 4
        reasons.append("Compliance risk increased due to significant GSTR-2A/3B mismatch.")
    elif gstr_gap_ratio is not None:
        component["compliance"] += 1
    if component["compliance"] < WEIGHTS["compliance"]:
        reasons.append("Compliance/legal references require closer review.")

    # Litigation and promoter risk from research findings.
    high_findings = _severity_count(findings, "high")
    medium_findings = _severity_count(findings, "medium")
    component["litigation_promoter"] -= min(14, high_findings * 6)
    component["litigation_promoter"] -= min(6, medium_findings * 2)
    if high_findings > 0:
        reasons.append("High-severity secondary research findings detected.")

    # Sector outlook.
    base_risk = SECTOR_BASE_RISK.get(sector, 0.5)
    component["sector_outlook"] -= round(base_risk * 6, 2)
    if base_risk >= 0.65:
        reasons.append(f"{sector} currently mapped to high baseline sector risk.")

    # Primary due diligence notes.
    adjustment, note_reasons = _due_diligence_adjustment(due_diligence_note)
    component["primary_due_diligence"] += adjustment
    reasons.extend(note_reasons)

    # Clamp each component between 0 and its weight.
    for key, weight in WEIGHTS.items():
        component[key] = round(_clamp(component[key], 0.0, float(weight)), 2)

    total = round(sum(component.values()), 2)

    if total >= 75:
        decision = "LEND"
    elif total >= 60:
        decision = "CONDITIONAL_REVIEW"
    else:
        decision = "REJECT"

    revenue_base = signals.get("gst_revenue_estimate") or signals.get("bank_inflow_estimate") or 50_000_000
    if decision == "REJECT":
        suggested_limit = 0.0
    else:
        suggested_limit = float(revenue_base) * 0.15 * (total / 100.0)
        suggested_limit = round(suggested_limit, 2)

    if total >= 80:
        premium = 1.5
    elif total >= 70:
        premium = 2.5
    elif total >= 60:
        premium = 3.5
    else:
        premium = 5.5

    interest_rate = round(9.0 + premium, 2)

    if not reasons:
        reasons.append(f"{company_name} has no major risk flags from available input files.")

    return ScoreResult(
        total_score=total,
        component_scores=component,
        decision=decision,
        suggested_limit_inr=suggested_limit,
        suggested_interest_rate=interest_rate,
        risk_premium=premium,
        key_reasons=reasons[:6],
    )
