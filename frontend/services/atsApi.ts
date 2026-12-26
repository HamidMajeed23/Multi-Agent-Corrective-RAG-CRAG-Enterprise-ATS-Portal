import {
  JobPosting,
  ATSEvaluationResult,
  BulletRewriteResult,
  LeaderboardEntry,
  SemanticSearchHit,
} from "@/types/ats";

const API_BASE = "/api/v1/ats";

export async function fetchJobs(): Promise<JobPosting[]> {
  const res = await fetch(`${API_BASE}/jobs`, { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load job postings");
  return res.json();
}

export async function createJobPosting(payload: {
  title: string;
  department?: string;
  location: string;
  experience_required_years: number;
  description: string;
  required_skills: string[];
  preferred_skills: string[];
}): Promise<JobPosting> {
  const res = await fetch(`${API_BASE}/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to create job posting");
  }
  return res.json();
}

export async function evaluateResume(
  jobId: string,
  file: File
): Promise<ATSEvaluationResult> {
  const formData = new FormData();
  formData.append("job_id", jobId);
  formData.append("file", file);

  const res = await fetch(`${API_BASE}/evaluate`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Resume evaluation failed");
  }
  return res.json();
}

export async function fetchJobLeaderboard(
  jobId: string
): Promise<LeaderboardEntry[]> {
  const res = await fetch(`${API_BASE}/jobs/${jobId}/leaderboard`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Failed to fetch candidate leaderboard");
  return res.json();
}

export async function rewriteBulletPoint(
  resumeId: string,
  jobId: string,
  originalBullet: string
): Promise<BulletRewriteResult> {
  const res = await fetch(`${API_BASE}/rewrite-bullet`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      resume_id: resumeId,
      job_id: jobId,
      original_bullet: originalBullet,
    }),
  });
  if (!res.ok) throw new Error("Failed to optimize bullet point");
  return res.json();
}

export async function searchCandidatesSemantic(
  query: string,
  minScore = 0,
  topK = 5
): Promise<SemanticSearchHit[]> {
  const res = await fetch(`${API_BASE}/search-candidates`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, min_score: minScore, top_k: topK }),
  });
  if (!res.ok) throw new Error("Semantic candidate search failed");
  return res.json();
}