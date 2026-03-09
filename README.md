# Intelli-Credit Sample Prototype

Sample hackathon prototype for an AI-assisted corporate credit appraisal flow.

## What this prototype includes

- Multi-file ingestion (`PDF`, `CSV`, `TXT`, `XLSX`)
- Basic unstructured extraction from PDFs
- Structured signal synthesis (`GST` vs `bank` consistency heuristics)
- GSTR-2A vs GSTR-3B ITC mismatch checks
- Secondary research agent with optional live citations (GNews API)
- Explainable scoring and recommendation
- Auto-generated CAM output with downloadable `MD`, `DOCX`, and `PDF`

## Run locally

```bash
python3 -m pip install -r requirements.txt
streamlit run app.py
```

Optional for live citations:

```bash
export GNEWS_API_KEY="your_key_here"
```

## Suggested sample inputs

- `gst_returns.csv` (rows with taxable/sales columns)
- `gstr2a.csv` and `gstr3b.csv` (ITC columns to test mismatch logic)
- `bank_statement.csv` (credit/amount columns)
- Annual report PDF or legal notice PDF
- Optional due diligence notes in sidebar

## Notes

- This is an MVP prototype for hackathon demonstration.
- Live research gracefully falls back if `GNEWS_API_KEY` is missing or API fails.
- `DOCX` export requires `python-docx`; `PDF` export requires `reportlab`.
