import re
from typing import List, Optional

import streamlit as st
from pydantic import BaseModel, Field
from PyPDF2 import PdfReader


class flaggedClause(BaseModel):
    title: str = Field(description="Short title or classification of the legal clause or issue found.")
    risk_level: str = Field(description="Must be one of: High, Medium, or Low.")
    original_text: str = Field(description="The actual snippet of text extracted verbatim from the contract that poses the risk.")
    explanation: str = Field(description="A brief explanation of why this clause constitutes a legal or commercial risk.")
    alternative: str = Field(description="A recommended rewrite or safer phrasing of the clause to protect the user.")


class ContractAnalysisResult(BaseModel):
    overall_risk_score: int = Field(description="Overall legal risk rating for the document from 0 to 100.")
    summary_verdict: str = Field(description="A concise executive summary containing the overall legal verdict and main takeaways.")
    flagged_clauses: List[flaggedClause] = Field(description="A detailed list of specific risky clauses identified inside the document.")


def extract_pdf_text(uploaded_file) -> str:
    pdf_reader = PdfReader(uploaded_file)
    raw_text = ""
    for page in pdf_reader.pages:
        text = page.extract_text()
        if text:
            raw_text += text + "\n"
    return raw_text


def extract_snippet(raw_text: str, pattern: str, window: int = 180) -> str:
    match = re.search(pattern, raw_text, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return ""
    start = max(0, match.start() - window // 2)
    end = min(len(raw_text), match.end() + window // 2)
    return raw_text[start:end].strip()


def build_clause(
    title: str,
    risk_level: str,
    pattern: str,
    explanation: str,
    alternative: str,
    raw_text: str,
) -> Optional[flaggedClause]:
    snippet = extract_snippet(raw_text, pattern)
    if not snippet:
        return None
    return flaggedClause(
        title=title,
        risk_level=risk_level,
        original_text=snippet,
        explanation=explanation,
        alternative=alternative,
    )


def process_and_analyze_legal_doc(uploaded_file) -> ContractAnalysisResult:
    """Extract text from a PDF and run a local rules-based legal risk analysis."""
    raw_text = extract_pdf_text(uploaded_file)
    if not raw_text.strip():
        raise ValueError("Could not extract legible text from this PDF. It might be scanned. Please use a digital text PDF.")

    checks = [
        (
            "Uncapped Liability",
            "High",
            r"unlimited liability|uncapped liability|liability .*? (?:shall|is) .*? unlimited|all damages",
            "The clause appears to expose one party to open-ended liability without a clear cap.",
            "Add a reasonable liability cap and exclude indirect, incidental, and consequential damages.",
        ),
        (
            "Indemnification Burden",
            "High",
            r"indemnif(?:y|ication)|hold harmless",
            "This clause may shift broad defense and reimbursement obligations onto one side.",
            "Limit indemnity to third-party claims, define triggers narrowly, and carve out misuse by the other party.",
        ),
        (
            "Auto-Renewal",
            "Medium",
            r"auto-?renew|automatically renew|renew(?:s|al) .*? unless",
            "The contract may renew automatically without active approval, which can trap the user in a longer term.",
            "Require explicit written renewal approval and a clear opt-out notice period.",
        ),
        (
            "Termination Restriction",
            "Medium",
            r"terminate(?:d|ion)? .*? only for cause|sole discretion|non-cancelable|irrevocable",
            "Termination rights may be too narrow or one-sided, limiting the user’s exit options.",
            "Add mutual termination rights, cure periods, and termination for convenience where appropriate.",
        ),
        (
            "IP Ownership Risk",
            "High",
            r"intellectual property|ip ownership|work product|assignment|all rights, title and interest",
            "The IP language may transfer or reserve more rights than expected and should be reviewed carefully.",
            "Clarify pre-existing IP, license scope, and any assignment of newly created work product.",
        ),
        (
            "Governing Law / Venue",
            "Medium",
            r"governing law|exclusive jurisdiction|venue|forum selection",
            "The governing law or dispute venue may be unfavorable or expensive to enforce.",
            "Choose a neutral jurisdiction or negotiate a venue that is practical for both parties.",
        ),
        (
            "Confidentiality",
            "Low",
            r"confidential|non-disclosure|nondisclosure",
            "Confidentiality obligations are present and should be checked for scope and survival period.",
            "Define the confidential information scope, exclusions, and duration clearly.",
        ),
    ]

    flagged_clauses: List[flaggedClause] = []
    overall_risk_score = 0

    for title, risk_level, pattern, explanation, alternative in checks:
        clause = build_clause(title, risk_level, pattern, explanation, alternative, raw_text)
        if clause:
            flagged_clauses.append(clause)
            if risk_level == "High":
                overall_risk_score += 30
            elif risk_level == "Medium":
                overall_risk_score += 15
            else:
                overall_risk_score += 5

    overall_risk_score = min(100, overall_risk_score)
    if overall_risk_score >= 70:
        summary_verdict = "High-risk contract with multiple clauses that should be negotiated before signing."
    elif overall_risk_score >= 35:
        summary_verdict = "Moderate-risk contract with several provisions worth revising before execution."
    elif flagged_clauses:
        summary_verdict = "Lower-risk contract, but a few clauses still merit careful review."
    else:
        summary_verdict = "No major risk patterns were detected by the local review rules."

    return ContractAnalysisResult(
        overall_risk_score=overall_risk_score,
        summary_verdict=summary_verdict,
        flagged_clauses=flagged_clauses,
    )


st.set_page_config(page_title="AL Legal Document Analyzer", layout="wide")
st.title("⚖️ Smart Contract & Legal Document Risk Analyzer")
st.write("Upload any legal agreement or smart contract spec to instantly identify hidden vulnerabilities, risk rankings, and safer alternative language.")

uploaded_file = st.file_uploader("Upload contract (PDF Format)", type=["pdf"])

if uploaded_file:
    if st.button("🚀 Analyze Document"):
        with st.spinner("Parsing document and generating risk assessments..."):
            try:
                results = process_and_analyze_legal_doc(uploaded_file)
                st.session_state["analysis_results"] = results
                st.success("Analysis complete!")
            except Exception as e:
                st.error(f"An error occurred: {e}")

if "analysis_results" in st.session_state:
    results: ContractAnalysisResult = st.session_state["analysis_results"]
    st.markdown("---")
    st.subheader("📊 Executive Review Dashboard")

    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        st.metric(label="Overall Document Risk Rating", value=f"{results.overall_risk_score}/100")
    with col2:
        st.metric(label="Total Risk Flags found", value=len(results.flagged_clauses))
    with col3:
        st.info(f"**Verdict Overview:** {results.summary_verdict}")

    st.markdown("### 🔍 Specific Clause-by-Clause Findings Breakdown")
    filter_level = st.multiselect("Filter Flags by Severity:", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])

    found_flags = False
    for i, clause in enumerate(results.flagged_clauses):
        if clause.risk_level in filter_level:
            found_flags = True
            badge_color = "🔴" if clause.risk_level == "High" else "🟡" if clause.risk_level == "Medium" else "🟢"
            with st.expander(f"{badge_color} Block #{i + 1}: {clause.title} ({clause.risk_level} Risk)"):
                st.markdown(f"**⚠️ Risk Explanation:**\n{clause.explanation}")
                inner_col1, inner_col2 = st.columns(2)
                with inner_col1:
                    st.markdown("<div style='background-color:rgba(225,0,0,0.05); padding:10px;border-radius:5px;'>", unsafe_allow_html=True)
                    st.caption("🔴 Original Risk Wording:")
                    st.write(clause.original_text)
                    st.markdown("</div>", unsafe_allow_html=True)
                with inner_col2:
                    st.markdown("<div style='background-color:rgba(0,255,0,0.05);padding:10px;border-radius:5px;'>", unsafe_allow_html=True)
                    st.caption("🟢 Recommended Safe Rewrite Alternative:")
                    st.write(clause.alternative)
                    st.markdown("</div>", unsafe_allow_html=True)

    if not found_flags:
        st.info("No risk clauses match your currently selected severity filter presets.")
