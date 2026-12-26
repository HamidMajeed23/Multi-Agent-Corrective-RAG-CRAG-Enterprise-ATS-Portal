export interface JobPosting {
  id: string;
  title: string;
  department?: string | null;
  location: string;
  experience_required_years: number;
  description: string;
  required_skills: string[];
  preferred_skills: string[];
  is_active: boolean;
  created_at: string;
}

export interface ScoreBreakdown {
  overall_ats_score: number;
  semantic_experience_score: number;
  keyword_skill_score: number;
  impact_metrics_score: number;
  formatting_structure_score: number;
}

export interface FormattingAudit {
  is_ats_readable: boolean;
  detected_sections: string[];
  missing_sections: string[];
  quantified_bullets_count: number;
  total_bullets_count: number;
  warnings: string[];
}

export interface EvidenceCitation {
  chunk_index: number;
  similarity_score: number;
  snippet: string;
}

export interface ATSEvaluationResult {
  evaluation_id: string;
  job_id: string;
  resume_id: string;
  candidate_name: string;
  job_title: string;
  scores: ScoreBreakdown;
  matched_skills: string[];
  missing_skills: string[];
  formatting_audit: FormattingAudit;
  evidence_citations: EvidenceCitation[];
  ai_gap_analysis: string;
  improvement_suggestions: string[];
  created_at: string;
}

export interface BulletRewriteResult {
  original_bullet: string;
  rewritten_bullet: string;
  added_keywords: string[];
  rationale: string;
}

export interface LeaderboardEntry {
  evaluation_id: string;
  resume_id: string;
  candidate_name: string;
  candidate_email?: string | null;
  total_experience_years: number;
  overall_ats_score: number;
  semantic_experience_score: number;
  keyword_skill_score: number;
  matched_skills: string[];
  missing_skills: string[];
  is_ats_readable: boolean;
  evaluated_at: string;
}

export interface SemanticSearchHit {
  resume_id: string;
  candidate_name: string;
  candidate_email?: string | null;
  experience_years: number;
  overall_ats_score: number;
  semantic_match_score: number;
  skills: string[];
  evidence_snippet: string;
}