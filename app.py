from __future__ import annotations

import pandas as pd
import streamlit as st

from prototype.cam import build_cam_markdown
from prototype.exporters import (
    docx_export_available,
    markdown_to_docx_bytes,
    markdown_to_pdf_bytes,
    pdf_export_available,
)
from prototype.parsing import parse_uploaded_documents, synthesize_signals
from prototype.research import run_secondary_research
from prototype.scoring import score_application


SECTORS = [
    "Manufacturing",
    "NBFC",
    "Real Estate",
    "Retail",
    "Logistics",
    "Pharma",
    "IT Services",
    "Other",
]


def _display_document_summaries(df: pd.DataFrame) -> None:
    st.subheader("Parsed Document Summary")
    st.dataframe(df, use_container_width=True, hide_index=True)


def _display_signals(signals: dict) -> None:
    st.subheader("Extracted Signals")
    gst_gap = signals.get("gst_bank_gap_ratio")
    gstr_gap = signals.get("gstr_2a_3b_gap_ratio")

    col1, col2, col3 = st.columns(3)
    col1.metric("GST Revenue Estimate", f"{signals.get('gst_revenue_estimate') or 0:,.0f}")
    col2.metric("Bank Inflow Estimate", f"{signals.get('bank_inflow_estimate') or 0:,.0f}")
    col3.metric("GST-Bank Gap Ratio", gst_gap if gst_gap is not None else "N/A")
    col4, col5, col6 = st.columns(3)
    col4.metric("GSTR-2A ITC Estimate", f"{signals.get('gstr2a_itc_estimate') or 0:,.0f}")
    col5.metric("GSTR-3B ITC Claimed", f"{signals.get('gstr3b_itc_claimed_estimate') or 0:,.0f}")
    col6.metric("GSTR-2A/3B Gap", gstr_gap if gstr_gap is not None else "N/A")
    st.write(
        {
            "possible_circular_trading": signals.get("possible_circular_trading"),
            "gstr_2a_3b_mismatch_flag": signals.get("gstr_2a_3b_mismatch_flag"),
            "gstr_2a_3b_comment": signals.get("gstr_2a_3b_comment"),
            "high_risk_keyword_hits": signals.get("high_risk_keyword_hits"),
            "medium_risk_keyword_hits": signals.get("medium_risk_keyword_hits"),
            "table_count": signals.get("table_count"),
        }
    )


def main() -> None:
    st.set_page_config(page_title="Intelli-Credit Prototype", layout="wide")
    st.title("Intelli-Credit: Sample Hackathon Prototype")
    st.caption("Prototype for AI-assisted corporate credit appraisal memo generation.")

    with st.sidebar:
        st.header("Borrower Profile")
        company_name = st.text_input("Company Name", value="Acme Industries Pvt Ltd")
        sector = st.selectbox("Sector", options=SECTORS, index=0)
        due_diligence_note = st.text_area(
            "Primary Due Diligence Notes",
            value="Factory found operating at 40% capacity; receivable cycle stretched in last quarter.",
            height=120,
        )
        enable_live_research = st.checkbox("Enable live web research (GNews API)", value=True)
        st.caption("For live citations set environment variable: GNEWS_API_KEY")

    uploaded_files = st.file_uploader(
        "Upload source files (PDF, CSV, TXT, XLSX)",
        type=["pdf", "csv", "txt", "xlsx", "xls"],
        accept_multiple_files=True,
    )

    run = st.button("Analyze and Generate CAM", type="primary")
    if not run:
        st.info("Upload files, set borrower profile, then click Analyze.")
        return

    if not uploaded_files:
        st.warning("Please upload at least one document to run the prototype.")
        return

    summaries, tables, combined_text = parse_uploaded_documents(uploaded_files)
    signals = synthesize_signals(tables, combined_text)
    research_result = run_secondary_research(
        company_name,
        sector,
        combined_text + "\n" + due_diligence_note,
        enable_live=enable_live_research,
    )
    score = score_application(company_name, sector, signals, research_result.findings, due_diligence_note)
    cam_markdown = build_cam_markdown(
        company_name,
        sector,
        score,
        signals,
        research_result.findings,
        research_result.citations,
        research_result.live_status,
        due_diligence_note,
    )

    summary_df = pd.DataFrame(
        [
            {
                "name": s.name,
                "file_type": s.file_type,
                "rows": s.rows,
                "text_chars": s.text_chars,
                "excerpt_or_columns": s.excerpt,
                "parse_errors": "; ".join(s.parse_errors),
            }
            for s in summaries
        ]
    )
    _display_document_summaries(summary_df)
    _display_signals(signals)

    st.subheader("Secondary Research Findings")
    findings_df = pd.DataFrame(
        [
            {"title": f.title, "severity": f.severity, "source": f.source, "evidence": f.evidence}
            for f in research_result.findings
        ]
    )
    st.dataframe(findings_df, use_container_width=True, hide_index=True)
    st.caption(research_result.live_status)

    st.subheader("Live Citations")
    citations_df = pd.DataFrame(
        [
            {
                "title": c.title,
                "source": c.source,
                "published_at": c.published_at,
                "url": c.url,
                "query": c.query,
            }
            for c in research_result.citations
        ]
    )
    if not citations_df.empty:
        st.dataframe(citations_df, use_container_width=True, hide_index=True)
    else:
        st.info("No live citations available. Set GNEWS_API_KEY and re-run.")

    st.subheader("Recommendation")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Decision", score.decision)
    col2.metric("Total Score", f"{score.total_score}/100")
    col3.metric("Suggested Limit", f"INR {score.suggested_limit_inr:,.0f}")
    col4.metric("Interest Rate", f"{score.suggested_interest_rate}%")

    st.write("Top Explainable Drivers")
    for reason in score.key_reasons:
        st.write(f"- {reason}")

    st.subheader("Generated Credit Appraisal Memo (CAM)")
    st.markdown(cam_markdown)
    st.download_button(
        "Download CAM (.md)",
        data=cam_markdown.encode("utf-8"),
        file_name=f"{company_name.strip().replace(' ', '_')}_CAM.md",
        mime="text/markdown",
    )

    if docx_export_available():
        docx_bytes = markdown_to_docx_bytes(cam_markdown)
        st.download_button(
            "Download CAM (.docx)",
            data=docx_bytes,
            file_name=f"{company_name.strip().replace(' ', '_')}_CAM.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    else:
        st.caption("DOCX export unavailable. Install: python-docx")

    if pdf_export_available():
        pdf_bytes = markdown_to_pdf_bytes(cam_markdown)
        st.download_button(
            "Download CAM (.pdf)",
            data=pdf_bytes,
            file_name=f"{company_name.strip().replace(' ', '_')}_CAM.pdf",
            mime="application/pdf",
        )
    else:
        st.caption("PDF export unavailable. Install: reportlab")


if __name__ == "__main__":
    main()
