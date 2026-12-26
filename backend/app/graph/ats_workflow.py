import re
import json
import math
import logging
from collections import Counter
from typing import TypedDict, List, Dict, Any
import numpy as np
from langgraph.graph import StateGraph, END

from backend.app.services.llm import get_llm
from backend.app.rag.embeddings import EmbeddingFactory
from backend.app.models.schemas import ParsedResumeSchema, FormattingAuditSchema

logger = logging.getLogger("advanced_rag.ats")


class ATSGraphState(TypedDict):
    raw_resume_text: str
    job_title: str
    job_description: str
    required_skills: List[str]
    preferred_skills: List[str]
    experience_required_years: float

    # Intermediate & Final Outputs
    parsed_resume: Dict[str, Any]
    formatting_audit: Dict[str, Any]
    matched_skills: List[str]
    missing_skills: List[str]
    keyword_skill_score: float
    semantic_experience_score: float
    impact_metrics_score: float
    formatting_structure_score: float
    education_match_score: float
    education_match_note: str
    overall_ats_score: float
    evidence_citations: List[Dict[str, Any]]
    ai_gap_analysis: str
    improvement_suggestions: List[str]


def _extract_text_content(resp_content: Any) -> str:
    if isinstance(resp_content, str):
        return resp_content.strip()
    if isinstance(resp_content, list):
        return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in resp_content).strip()
    return str(resp_content).strip()


def _bm25_scores(query: str, docs: List[str], k1: float = 1.5, b: float = 0.75) -> np.ndarray:
    """Lightweight pure-Python Okapi BM25 scorer for Hybrid Retrieval."""
    tokenize = lambda s: re.findall(r"[a-z0-9\+\#\.]+", s.lower())
    q_tokens = tokenize(query)
    doc_tokens = [tokenize(d) for d in docs]
    n_docs = len(docs)
    if n_docs == 0 or not q_tokens:
        return np.zeros(n_docs)

    avgdl = sum(len(dt) for dt in doc_tokens) / max(n_docs, 1)
    df = Counter()
    for dt in doc_tokens:
        for t in set(dt):
            df[t] += 1

    scores = np.zeros(n_docs)
    for i, dt in enumerate(doc_tokens):
        tf = Counter(dt)
        dl = len(dt)
        score = 0.0
        for q in q_tokens:
            if q not in tf:
                continue
            idf = math.log((n_docs - df[q] + 0.5) / (df[q] + 0.5) + 1.0)
            freq = tf[q]
            denom = freq + k1 * (1.0 - b + b * (dl / max(avgdl, 1e-8)))
            score += idf * ((freq * (k1 + 1.0)) / max(denom, 1e-8))
        scores[i] = score
    return scores


# --- NODE 1: Structured Resume Parser & ATS Formatting Auditor ---
async def parse_and_audit_node(state: ATSGraphState) -> Dict[str, Any]:
    raw_text = state["raw_resume_text"]
    llm = get_llm()

    text_lower = raw_text.lower()
    expected_sections = ["experience", "education", "skills", "projects"]
    detected_sections = [sec for sec in expected_sections if re.search(rf"\b{sec}\b", text_lower)]
    missing_sections = [sec for sec in expected_sections if sec not in detected_sections]

    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    bullet_lines = [l for l in lines if l.startswith(("-", "•", "*", "▪")) or len(l.split()) >= 6]
    quantified_bullets = [
        l for l in bullet_lines
        if re.search(r"(\d+%|\$\d+|\d+\+|\d+x|\d+\s*(users|ms|seconds|requests|clients|projects|models|years))", l.lower())
    ]

    warnings = []
    if len(raw_text.strip()) < 250:
        warnings.append("Extracted text is very short; PDF may contain scanned images or non-standard encoding.")
    if "|" in raw_text and raw_text.count("|") > 10:
        warnings.append("Heavy table/pipe characters detected; complex multi-column tables can break legacy ATS parsers.")
    if not re.search(r"[\w\.-]+@[\w\.-]+\.\w+", raw_text):
        warnings.append("No valid email address detected in resume text.")
    if missing_sections:
        warnings.append(f"Standard ATS sections missing: {', '.join(s.title() for s in missing_sections)}.")

    is_ats_readable = len(raw_text.strip()) >= 250 and len(missing_sections) <= 2

    formatting_audit = FormattingAuditSchema(
        is_ats_readable=is_ats_readable,
        detected_sections=detected_sections,
        missing_sections=missing_sections,
        quantified_bullets_count=len(quantified_bullets),
        total_bullets_count=max(len(bullet_lines), 1),
        warnings=warnings,
    ).model_dump()

    section_ratio = len(detected_sections) / len(expected_sections)
    readability_bonus = 20.0 if is_ats_readable else 0.0
    formatting_structure_score = round(min(100.0, (section_ratio * 80.0) + readability_bonus), 2)

    quant_ratio = min(1.0, len(quantified_bullets) / 5.0)
    impact_metrics_score = round(quant_ratio * 100.0, 2)

    extraction_prompt = f"""Extract structured information from the following resume text.
Return ONLY valid JSON matching this exact schema:
{{
  "candidate_name": "Full Name",
  "email": "email or null",
  "phone": "phone or null",
  "summary": "short professional summary",
  "skills": ["skill1", "skill2"],
  "total_experience_years": 0.0,
  "experience": [{{"role": "", "company": "", "duration": "", "highlights": []}}],
  "education": [{{"degree": "", "institution": "", "year": ""}}],
  "projects": [{{"name": "", "tech_stack": [], "description": ""}}],
  "certifications": []
}}

Resume Text:
{raw_text[:8000]}
"""
    try:
        response = await llm.ainvoke(extraction_prompt)
        content = _extract_text_content(response.content)
        content = re.sub(r"^```json\s*|\s*```$", "", content, flags=re.MULTILINE).strip()
        parsed_dict = json.loads(content)
        parsed_resume = ParsedResumeSchema(**parsed_dict).model_dump()
    except Exception as e:
        logger.warning(f"Structured resume LLM parse fallback triggered: {e}")
        parsed_resume = ParsedResumeSchema(skills=[]).model_dump()

    return {
        "parsed_resume": parsed_resume,
        "formatting_audit": formatting_audit,
        "formatting_structure_score": formatting_structure_score,
        "impact_metrics_score": impact_metrics_score,
    }


# --- NODE 2: Deterministic Skill & Education/Qualification Matcher ---
async def skill_matcher_node(state: ATSGraphState) -> Dict[str, Any]:
    raw_lower = state["raw_resume_text"].lower()
    extracted_skills = [s.lower() for s in state["parsed_resume"].get("skills", [])]

    req_skills = state.get("required_skills", [])
    pref_skills = state.get("preferred_skills", [])

    if not req_skills:
        common_tech = [
            "python", "fastapi", "django", "flask", "langgraph", "langchain", "rag",
            "qdrant", "postgresql", "redis", "docker", "kubernetes", "aws", "azure",
            "next.js", "react", "typescript", "pytorch", "tensorflow", "sql", "git", "linux"
        ]
        jd_lower = state["job_description"].lower()
        req_skills = [t for t in common_tech if re.search(rf"\b{re.escape(t)}\b", jd_lower)]

    matched, missing = [], []

    def is_skill_present(skill: str) -> bool:
        s_clean = skill.strip().lower()
        if s_clean in extracted_skills:
            return True
        return bool(re.search(rf"\b{re.escape(s_clean)}\b", raw_lower))

    req_matched = 0
    for skill in req_skills:
        if is_skill_present(skill):
            matched.append(skill)
            req_matched += 1
        else:
            missing.append(skill)

    pref_matched = 0
    for skill in pref_skills:
        if is_skill_present(skill):
            if skill not in matched:
                matched.append(skill)
            pref_matched += 1
        else:
            if skill not in missing:
                missing.append(skill)

    req_score = (req_matched / len(req_skills) * 100.0) if req_skills else 100.0
    if pref_skills:
        pref_score = (pref_matched / len(pref_skills) * 100.0)
        keyword_skill_score = round((req_score * 0.80) + (pref_score * 0.20), 2)
    else:
        keyword_skill_score = round(req_score, 2)

    # Deterministic Education / Qualification Matching
    jd_lower = state["job_description"].lower()
    edu_entries = state["parsed_resume"].get("education", [])
    edu_text = " ".join(
        f"{e.get('degree', '')} {e.get('institution', '')}" for e in edu_entries
    ).lower() + " " + raw_lower

    degree_levels = {
        "phd": ["phd", "doctorate"],
        "master": ["master", "ms ", "m.s.", "msc", "m.sc"],
        "bachelor": ["bachelor", "bs ", "b.s.", "bs-it", "bsit", "bsc", "b.sc", "computer science", "information technology", "software engineering"],
    }
    jd_req_level = None
    for lvl in ("phd", "master", "bachelor"):
        if any(k in jd_lower for k in degree_levels[lvl]):
            jd_req_level = lvl
            break

    if any(k in edu_text for k in degree_levels["phd"]):
        cand_level = "phd"
    elif any(k in edu_text for k in degree_levels["master"]):
        cand_level = "master"
    elif any(k in edu_text for k in degree_levels["bachelor"]):
        cand_level = "bachelor"
    else:
        cand_level = None

    rank = {None: 0, "bachelor": 1, "master": 2, "phd": 3}
    if jd_req_level is None:
        education_match_score = 100.0 if edu_entries else 70.0
        education_match_note = "Education present in resume; no strict degree tier specified in JD."
    elif rank[cand_level] >= rank[jd_req_level]:
        education_match_score = 100.0
        education_match_note = f"Meets/exceeds JD qualification ({cand_level.title()} detected for {jd_req_level.title()} requirement)."
    elif cand_level is not None:
        education_match_score = 65.0
        education_match_note = f"Partial qualification match ({cand_level.title()} detected vs {jd_req_level.title()} preferred)."
    else:
        education_match_score = 30.0
        education_match_note = f"JD mentions {jd_req_level.title()} qualification; not clearly detected in resume."

    return {
        "matched_skills": matched,
        "missing_skills": missing,
        "keyword_skill_score": keyword_skill_score,
        "education_match_score": education_match_score,
        "education_match_note": education_match_note,
    }


# --- NODE 3: Hybrid Retrieval (Dense Vector + BM25 + RRF) & Semantic Experience Grader ---
async def semantic_experience_node(state: ATSGraphState) -> Dict[str, Any]:
    embeddings = EmbeddingFactory.get_embeddings()
    raw_text = state["raw_resume_text"]
    jd_text = f"{state['job_title']}\n{state['job_description']}"

    chunks = [c.strip() for c in raw_text.split("\n\n") if len(c.strip()) > 40]
    if not chunks:
        chunks = [raw_text[i:i+600] for i in range(0, len(raw_text), 600) if raw_text[i:i+600].strip()]
    chunks = chunks[:25]

    # 1. Dense Semantic Similarity (BAAI/bge-small-en-v1.5)
    jd_vec = np.array(embeddings.embed_query(jd_text[:2000]))
    chunk_vecs = np.array(embeddings.embed_documents([c[:1000] for c in chunks]))
    norms = np.linalg.norm(chunk_vecs, axis=1) * np.linalg.norm(jd_vec)
    dense_scores = np.dot(chunk_vecs, jd_vec) / np.maximum(norms, 1e-8)

    # 2. Sparse Lexical Similarity (BM25)
    bm25_scores = _bm25_scores(jd_text, chunks)

    # 3. Reciprocal Rank Fusion (RRF) combining Dense + BM25
    k_rrf = 60
    dense_ranks = {idx: r for r, idx in enumerate(np.argsort(dense_scores)[::-1])}
    bm25_ranks = {idx: r for r, idx in enumerate(np.argsort(bm25_scores)[::-1])}
    rrf_scores = np.array([
        (1.0 / (k_rrf + dense_ranks[i] + 1)) + (1.0 / (k_rrf + bm25_ranks[i] + 1))
        for i in range(len(chunks))
    ])

    top_indices = np.argsort(rrf_scores)[::-1][:3]
    top_dense = [float(dense_scores[i]) for i in top_indices]
    avg_top_sim = sum(top_dense) / max(len(top_dense), 1)

    normalized_sim = np.clip((avg_top_sim - 0.40) / 0.45, 0.0, 1.0) * 100.0

    req_exp = state.get("experience_required_years", 0.0)
    cand_exp = float(state["parsed_resume"].get("total_experience_years", 0.0))
    exp_factor = 1.0 if req_exp <= 0 else min(1.0, (cand_exp + 0.5) / req_exp)

    semantic_experience_score = round((normalized_sim * 0.85) + (exp_factor * 100.0 * 0.15), 2)

    evidence_citations = [
        {
            "chunk_index": int(idx),
            "similarity_score": round(float(dense_scores[idx]), 3),
            "bm25_score": round(float(bm25_scores[idx]), 3),
            "retrieval_mode": "hybrid_dense_bm25_rrf",
            "snippet": chunks[idx][:300],
        }
        for idx in top_indices
    ]

    return {
        "semantic_experience_score": semantic_experience_score,
        "evidence_citations": evidence_citations,
    }


# --- NODE 4: Final Weighted Calculator & Grounded AI Gap Analyzer ---
async def final_score_and_gap_node(state: ATSGraphState) -> Dict[str, Any]:
    # Strict Deterministic Weighted Formula:
    # 35% Semantic/Hybrid Experience + 35% Hard Skills + 15% Impact Metrics + 10% ATS Structure + 5% Education Match
    overall_ats_score = round(
        (state["semantic_experience_score"] * 0.35)
        + (state["keyword_skill_score"] * 0.35)
        + (state["impact_metrics_score"] * 0.15)
        + (state["formatting_structure_score"] * 0.10)
        + (state["education_match_score"] * 0.05),
        2,
    )

    llm = get_llm()
    evidence_text = "\n".join([f"- {c['snippet']}" for c in state["evidence_citations"]])

    gap_prompt = f"""You are an expert ATS Career & Technical Recruiter Analyst.
Based STRICTLY on the deterministic evaluation metrics and hybrid-retrieved resume evidence below, provide a concise gap analysis and 4 actionable resume improvements. Do NOT invent scores.

Job Title: {state['job_title']}
Overall Deterministic ATS Score: {overall_ats_score}/100
Matched Skills: {state['matched_skills']}
Missing Skills: {state['missing_skills']}
Education Match: {state['education_match_note']}
Formatting Warnings: {state['formatting_audit'].get('warnings', [])}

Top Hybrid-Retrieved (Dense + BM25 RRF) Resume Evidence:
{evidence_text}

Return ONLY valid JSON:
{{
  "ai_gap_analysis": "2-3 sentence evidence-grounded explanation of strengths, education fit, and skill gaps.",
  "improvement_suggestions": ["Actionable tip 1", "Actionable tip 2", "Actionable tip 3", "Actionable tip 4"]
}}
"""
    try:
        resp = await llm.ainvoke(gap_prompt)
        raw_content = _extract_text_content(resp.content)
        clean_json = re.sub(r"^```json\s*|\s*```$", "", raw_content, flags=re.MULTILINE).strip()
        parsed_gap = json.loads(clean_json)
        ai_gap_analysis = parsed_gap.get("ai_gap_analysis", "Evaluation completed based on resume-JD alignment.")
        improvement_suggestions = parsed_gap.get("improvement_suggestions", [])
    except Exception as e:
        logger.warning(f"Gap analysis fallback triggered: {e}")
        ai_gap_analysis = f"Candidate matched {len(state['matched_skills'])} key skills with an overall ATS score of {overall_ats_score}/100. {state['education_match_note']}"
        improvement_suggestions = [
            f"Incorporate missing target skills where applicable: {', '.join(state['missing_skills'][:5])}."
            if state["missing_skills"] else "Maintain strong keyword alignment across project descriptions.",
            "Add measurable performance metrics (%, latency, scale) to project and experience bullets.",
        ]

    return {
        "overall_ats_score": overall_ats_score,
        "ai_gap_analysis": ai_gap_analysis,
        "improvement_suggestions": improvement_suggestions,
    }


def build_ats_graph():
    workflow = StateGraph(ATSGraphState)
    workflow.add_node("parse_and_audit", parse_and_audit_node)
    workflow.add_node("skill_matcher", skill_matcher_node)
    workflow.add_node("semantic_experience", semantic_experience_node)
    workflow.add_node("final_score_and_gap", final_score_and_gap_node)

    workflow.set_entry_point("parse_and_audit")
    workflow.add_edge("parse_and_audit", "skill_matcher")
    workflow.add_edge("skill_matcher", "semantic_experience")
    workflow.add_edge("semantic_experience", "final_score_and_gap")
    workflow.add_edge("final_score_and_gap", END)

    return workflow.compile()


ats_evaluation_graph = build_ats_graph()
