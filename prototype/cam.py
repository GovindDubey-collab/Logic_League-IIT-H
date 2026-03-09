from __future__ import annotations

from datetime import datetime

from prototype.research import ResearchCitation, ResearchFinding
from prototype.scoring import ScoreResult


def _fmt_inr(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"INR {value:,.2f}"


def build_cam_markdown(
    company_name: str,
    sector: str,
    score: ScoreResult,
    signals: dict,
    findings: list[ResearchFinding],
    citations: list[ResearchCitation],
    live_research_status: str,
    due_diligence_note: str,
) -> str:
    findings_lines = []
    for idx, finding in enumerate(findings, start=1):
        findings_lines.append(
            f"{idx}. [{finding.severity.upper()}] {finding.title} | Source: {finding.source} | Evidence: {finding.evidence}"
        )
    findings_blob = "\n".join(findings_lines) if findings_lines else "No notable findings."

    citation_lines = []
    for idx, citation in enumerate(citations, start=1):
        published = citation.published_at or "Unknown date"
        citation_lines.append(
            f"{idx}. {citation.title} | {citation.source} | {published} | {citation.url}"
        )
    citation_blob = "\n".join(citation_lines) if citation_lines else "No live citations available."

    reason_lines = [f"- {reason}" for reason in score.key_reasons]
    reason_blob = "\n".join(reason_lines)

    component_lines = [f"- {k}: {v}" for k, v in score.component_scores.items()]
    component_blob = "\n".join(component_lines)

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return f"""# Credit Appraisal Memo (CAM)

Generated at: {now}

## 1) Applicant Snapshot
- Company: {company_name}
- Sector: {sector}

## 2) Five Cs Summary
- Character: Derived from promoter/compliance/litigation text signals.
- Capacity: Estimated through GST-bank consistency and operating indicators.
- Capital: Approximated from uploaded structured financial data.
- Collateral: Placeholder in prototype (manual entry can be extended).
- Conditions: Sector baseline risk and current document context.

## 3) Extracted Signals
- GST Revenue Estimate: {_fmt_inr(signals.get("gst_revenue_estimate"))}
- Bank Inflow Estimate: {_fmt_inr(signals.get("bank_inflow_estimate"))}
- GST-Bank Gap Ratio: {signals.get("gst_bank_gap_ratio", "N/A")}
- GSTR-2A ITC Estimate: {_fmt_inr(signals.get("gstr2a_itc_estimate"))}
- GSTR-3B ITC Claimed Estimate: {_fmt_inr(signals.get("gstr3b_itc_claimed_estimate"))}
- GSTR-2A vs 3B Gap Ratio: {signals.get("gstr_2a_3b_gap_ratio", "N/A")}
- GSTR-2A/3B Mismatch Flag: {signals.get("gstr_2a_3b_mismatch_flag")}
- GSTR-2A/3B Comment: {signals.get("gstr_2a_3b_comment")}
- Circular Trading Heuristic Triggered: {signals.get("possible_circular_trading")}
- High-Risk Keyword Hits: {signals.get("high_risk_keyword_hits")}
- Medium-Risk Keyword Hits: {signals.get("medium_risk_keyword_hits")}

## 4) Secondary Research Findings
{findings_blob}

## 5) Live Research Citations
- Status: {live_research_status}
{citation_blob}

## 6) Primary Due Diligence Input
{due_diligence_note or "No additional notes submitted."}

## 7) Scoring and Decision
- Total Score: {score.total_score} / 100
- Decision: {score.decision}
- Suggested Limit: {_fmt_inr(score.suggested_limit_inr)}
- Suggested Interest Rate: {score.suggested_interest_rate}%
- Risk Premium: {score.risk_premium}%

### Component Scores
{component_blob}

### Explainable Drivers
{reason_blob}
"""
