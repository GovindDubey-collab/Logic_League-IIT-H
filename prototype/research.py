from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime

import requests


@dataclass
class ResearchFinding:
    title: str
    severity: str
    source: str
    evidence: str


@dataclass
class ResearchCitation:
    title: str
    url: str
    source: str
    published_at: str
    snippet: str
    query: str


@dataclass
class ResearchResult:
    findings: list[ResearchFinding]
    citations: list[ResearchCitation]
    live_enabled: bool
    live_status: str


SECTOR_BASE_RISK = {
    "Manufacturing": 0.45,
    "NBFC": 0.75,
    "Real Estate": 0.7,
    "Retail": 0.6,
    "Logistics": 0.55,
    "Pharma": 0.4,
    "IT Services": 0.35,
    "Other": 0.5,
}


def _severity_from_text(text: str) -> str:
    low = text.lower()
    high_keywords = ["fraud", "insolvency", "default", "bankruptcy", "liquidation", "sebi action"]
    medium_keywords = ["litigation", "penalty", "show cause", "delay", "dispute", "compliance"]

    if any(k in low for k in high_keywords):
        return "high"
    if any(k in low for k in medium_keywords):
        return "medium"
    return "low"


def _query_gnews_api(query: str, max_results: int) -> tuple[list[ResearchCitation], str]:
    api_key = os.getenv("GNEWS_API_KEY", "").strip()
    if not api_key:
        return [], "Live research disabled: set GNEWS_API_KEY to fetch web/news citations."

    try:
        response = requests.get(
            "https://gnews.io/api/v4/search",
            params={
                "q": query,
                "lang": "en",
                "country": "in",
                "max": max_results,
                "apikey": api_key,
            },
            timeout=8,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        return [], f"Live research call failed: {exc}"
    except ValueError as exc:
        return [], f"Live research response parse failed: {exc}"

    citations: list[ResearchCitation] = []
    for article in payload.get("articles", []):
        title = article.get("title", "").strip()
        url = article.get("url", "").strip()
        source = (article.get("source") or {}).get("name", "GNews")
        published_at = article.get("publishedAt", "")
        snippet = (article.get("description") or "").strip()
        if not title or not url:
            continue
        citations.append(
            ResearchCitation(
                title=title,
                url=url,
                source=source,
                published_at=published_at,
                snippet=snippet,
                query=query,
            )
        )

    if not citations:
        return [], "Live research ran successfully, but returned no relevant articles."
    return citations, f"Live research fetched {len(citations)} citations from GNews."


def _build_findings_from_citations(company_name: str, citations: list[ResearchCitation]) -> list[ResearchFinding]:
    findings: list[ResearchFinding] = []
    for citation in citations[:5]:
        evidence = citation.snippet if citation.snippet else f"Reference link: {citation.url}"
        severity = _severity_from_text(f"{citation.title} {citation.snippet}")
        findings.append(
            ResearchFinding(
                title=f"{company_name}: {citation.title}",
                severity=severity,
                source=f"{citation.source} | {citation.url}",
                evidence=evidence,
            )
        )
    return findings


def _normalize_iso_datetime(raw: str) -> str:
    if not raw:
        return ""
    try:
        normalized = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return normalized.strftime("%Y-%m-%d")
    except ValueError:
        return raw


def run_secondary_research(
    company_name: str,
    sector: str,
    combined_text: str,
    enable_live: bool = True,
    max_live_results: int = 8,
) -> ResearchResult:
    findings: list[ResearchFinding] = []
    citations: list[ResearchCitation] = []
    live_status = "Live research not requested."
    status_log: list[str] = []
    low_text = combined_text.lower()

    if "litigation" in low_text or "court" in low_text or "dispute" in low_text:
        findings.append(
            ResearchFinding(
                title=f"{company_name}: litigation signals detected",
                severity="high",
                source="Internal document corpus",
                evidence="Mentions of litigation/court/dispute were found in uploaded text.",
            )
        )

    if "rbi" in low_text or "regulation" in low_text or "compliance" in low_text:
        findings.append(
            ResearchFinding(
                title=f"{company_name}: compliance pressure indicators",
                severity="medium",
                source="Internal document corpus",
                evidence="Documents include regulatory or compliance-related mentions.",
            )
        )

    if "capacity" in low_text and ("40%" in low_text or "50%" in low_text):
        findings.append(
            ResearchFinding(
                title=f"{company_name}: utilization stress hint",
                severity="medium",
                source="Internal document corpus",
                evidence="Capacity utilization remarks suggest potential operational stress.",
            )
        )

    base_risk = SECTOR_BASE_RISK.get(sector, 0.5)
    severity = "low" if base_risk <= 0.45 else "medium" if base_risk <= 0.65 else "high"
    findings.append(
        ResearchFinding(
            title=f"Sector baseline risk: {sector}",
            severity=severity,
            source="Prototype sector model",
            evidence=f"Sector baseline risk score set to {base_risk:.2f}.",
        )
    )

    if enable_live:
        queries = [
            f'"{company_name}" promoter litigation India',
            f'"{company_name}" {sector} RBI regulation India',
        ]
        for query in queries:
            new_citations, status = _query_gnews_api(query, max_live_results // len(queries) or 1)
            status_log.append(status)
            citations.extend(new_citations)

        dedup: dict[str, ResearchCitation] = {}
        for citation in citations:
            citation.published_at = _normalize_iso_datetime(citation.published_at)
            dedup[citation.url] = citation
        citations = list(dedup.values())

        findings.extend(_build_findings_from_citations(company_name, citations))
        if status_log:
            live_status = " | ".join(dict.fromkeys(status_log))

    return ResearchResult(
        findings=findings,
        citations=citations,
        live_enabled=enable_live,
        live_status=live_status,
    )
