"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import {
  Briefcase,
  ArrowLeft,
  CheckCircle2,
  AlertCircle,
  Sparkles,
  FileText,
  Users,
  XCircle,
  ShieldCheck,
  Quote,
  Lightbulb,
  Search,
  Trophy,
  Trash2,
  Wand2,
  Lock,
  Shield,
  LogOut,
  Check,
  Copy,
  RefreshCw,
} from "lucide-react";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8001/api/v1";

interface JobItem {
  id: string;
  title: string;
  description: string;
  required_skills?: string[];
}

interface EvaluationResult {
  evaluation_id?: string;
  resume_id?: string;
  job_id?: string;
  job_title?: string;
  candidate_name?: string;
  overall_score?: number;
  score?: number;
  scores?: {
    overall_ats_score?: number;
    semantic_experience_score?: number;
    keyword_skill_score?: number;
    impact_metrics_score?: number;
    formatting_structure_score?: number;
  };
  matched_skills?: string[];
  missing_skills?: string[];
  formatting_audit?: {
    is_ats_readable?: boolean;
    detected_sections?: string[];
    missing_sections?: string[];
    quantified_bullets_count?: number;
    total_bullets_count?: number;
    warnings?: string[];
  };
  evidence_citations?: {
    chunk_index: number;
    similarity_score: number;
    snippet: string;
  }[];
  ai_gap_analysis?: string;
  improvement_suggestions?: string[];
  bullet_audit?: { bullet: string; severity: string; reason: string; weak_words?: string[] }[];
}

interface LeaderboardEntry {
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

interface CandidateSearchResult {
  resume_id: string;
  candidate_name: string;
  candidate_email?: string | null;
  experience_years: number;
  overall_ats_score: number;
  semantic_match_score: number;
  skills: string[];
  evidence_snippet: string;
}

function ScoreBar({
  label,
  value,
  colorClass,
}: {
  label: string;
  value?: number;
  colorClass: string;
}) {
  const safeValue = Math.max(0, Math.min(100, value ?? 0));

  return (
    <div className="space-y-1">
      <div className="flex justify-between text-[11px]">
        <span className="text-slate-400">{label}</span>
        <span className="font-semibold text-slate-200">{safeValue}%</span>
      </div>
      <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${colorClass}`}
          style={{ width: `${safeValue}%` }}
        />
      </div>
    </div>
  );
}

export default function ATSPortalPage() {
  // --- Authentication & RBAC State ---
  const [authToken, setAuthToken] = useState<string | null>(null);
  const [authUser, setAuthUser] = useState<{ id: string; full_name: string; email: string; role: string } | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authName, setAuthName] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [authLoading, setAuthLoading] = useState(false);

  useEffect(() => {
    const savedToken = typeof window !== "undefined" ? sessionStorage.getItem("ats_token") : null;
    const savedUser = typeof window !== "undefined" ? sessionStorage.getItem("ats_user") : null;
    if (savedToken && savedUser) {
      try {
        const parsed = JSON.parse(savedUser);
        setAuthToken(savedToken);
        setAuthUser(parsed);
        if (parsed.role === "recruiter" || parsed.role === "admin") {
          setActiveTab("recruiter");
        } else {
          setActiveTab("candidate");
        }
      } catch {
        sessionStorage.removeItem("ats_token");
        sessionStorage.removeItem("ats_user");
      }
    }
  }, []);

  const authHeaders = (extra: Record<string, string> = {}) => {
    const token = authToken || (typeof window !== "undefined" ? sessionStorage.getItem("ats_token") : null);
    return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
  };

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    setAuthLoading(true);
    try {
      const endpoint = authMode === "register" ? "/auth/register" : "/auth/login";
      const body = authMode === "register"
        ? { full_name: authName.trim(), email: authEmail.trim(), password: authPassword }
        : { email: authEmail.trim(), password: authPassword };
      const res = await fetch(`${API_BASE}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Authentication failed");
      }
      if (authMode === "register") {
        setAuthMode("login");
        setAuthPassword("");
        setAuthError(null);
        alert("Candidate account created! Please sign in with your email and password.");
        return;
      }
      sessionStorage.setItem("ats_token", data.access_token);
      sessionStorage.setItem("ats_user", JSON.stringify(data.user));
      setAuthToken(data.access_token);
      setAuthUser(data.user);
      setActiveTab(data.user.role === "recruiter" || data.user.role === "admin" ? "recruiter" : "candidate");
      setAuthPassword("");
    } catch (err: any) {
      setAuthError(err.message || "Authentication failed");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = () => {
    sessionStorage.removeItem("ats_token");
    sessionStorage.removeItem("ats_user");
    setAuthToken(null);
    setAuthUser(null);
    setActiveTab("candidate");
  };

  const [activeTab, setActiveTab] = useState<"candidate" | "recruiter" | "rag">(
    "candidate"
  );
  const [jobs, setJobs] = useState<JobItem[]>([]);
  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [file, setFile] = useState<File | null>(null);
  const [evaluation, setEvaluation] = useState<EvaluationResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string>("");

  // Recruiter form state
  const [jobTitle, setJobTitle] = useState("");
  const [jobSkills, setJobSkills] = useState("");
  const [jobDesc, setJobDesc] = useState("");
  const [jdMode, setJdMode] = useState<"text" | "upload">("text");
  const [jdFile, setJdFile] = useState<File | null>(null);

  // Recruiter leaderboard state
  const [leaderboardJobId, setLeaderboardJobId] = useState<string>("");
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [loadingLeaderboard, setLoadingLeaderboard] = useState(false);

  // Team & Access Management + Audit Logs state (Recruiter-only)
  const [recruiters, setRecruiters] = useState<Array<{
    id: string;
    full_name: string;
    email: string;
    role: string;
    is_active: boolean;
    created_by?: string | null;
    created_at?: string | null;
  }>>([]);
  const [auditLogs, setAuditLogs] = useState<Array<{
    id: string;
    actor_email: string;
    action: string;
    target_type: string;
    target_id?: string | null;
    details: string;
    created_at: string;
  }>>([]);
  const [newRecName, setNewRecName] = useState("");
  const [newRecEmail, setNewRecEmail] = useState("");
  const [newRecPassword, setNewRecPassword] = useState("");
  const [teamMsg, setTeamMsg] = useState<string | null>(null);
  const [teamErr, setTeamErr] = useState<string | null>(null);
  const [teamLoading, setTeamLoading] = useState(false);

  const loadTeamAndAudit = async () => {
    try {
      const [recRes, logRes] = await Promise.all([
        fetch(`${API_BASE}/auth/recruiters`, { headers: authHeaders() }),
        fetch(`${API_BASE}/auth/audit-logs?limit=100`, { headers: authHeaders() }),
      ]);
      if (recRes.ok) {
        setRecruiters(await recRes.json());
      }
      if (logRes.ok) {
        setAuditLogs(await logRes.json());
      }
    } catch {
      // ignore transient errors
    }
  };

  useEffect(() => {
    if (activeTab === "recruiter" && authUser?.role === "admin") {
      loadTeamAndAudit();
    }
  }, [activeTab, authUser?.role]);

  const handleCreateRecruiter = async (e: React.FormEvent) => {
    e.preventDefault();
    setTeamMsg(null);
    setTeamErr(null);
    setTeamLoading(true);
    try {
      const res = await fetch(`${API_BASE}/auth/create-recruiter`, {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          full_name: newRecName.trim(),
          email: newRecEmail.trim(),
          password: newRecPassword,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Failed to create recruiter");
      setNewRecName("");
      setNewRecEmail("");
      setNewRecPassword("");
      setTeamMsg(`Recruiter account created for ${data.email}`);
      await loadTeamAndAudit();
    } catch (err: any) {
      setTeamErr(err.message || "Failed to create recruiter");
    } finally {
      setTeamLoading(false);
    }
  };

  const handleToggleRecruiterStatus = async (userId: string, currentlyActive: boolean) => {
    setTeamMsg(null);
    setTeamErr(null);
    try {
      const action = currentlyActive ? "revoke" : "restore";
      const res = await fetch(`${API_BASE}/auth/recruiters/${userId}/${action}`, {
        method: "PATCH",
        headers: authHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Failed to ${action} access`);
      setTeamMsg(
        currentlyActive
          ? `Access revoked for ${data.email}`
          : `Access restored for ${data.email}`
      );
      await loadTeamAndAudit();
    } catch (err: any) {
      setTeamErr(err.message || "Action failed");
    }
  };

  // RAG Knowledge Base / Assistant state (admin + recruiter only)
  const [ragQuestion, setRagQuestion] = useState("");
  const [ragAnswer, setRagAnswer] = useState<string | null>(null);
  const [ragLoading, setRagLoading] = useState(false);
  const [ragErr, setRagErr] = useState<string | null>(null);
  const [ragDocs, setRagDocs] = useState<Array<any>>([]);
  const [ragFile, setRagFile] = useState<File | null>(null);
  const [ragMsg, setRagMsg] = useState<string | null>(null);

  const loadRagDocs = async () => {
    try {
      const res = await fetch(`${API_BASE}/documents`, { headers: authHeaders() });
      if (res.ok) {
        const data = await res.json();
        setRagDocs(Array.isArray(data) ? data : (data.documents || []));
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (activeTab === "rag" && (authUser?.role === "admin" || authUser?.role === "recruiter")) {
      loadRagDocs();
    }
  }, [activeTab, authUser?.role]);

  const handleRagQuery = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ragQuestion.trim()) return;
    setRagLoading(true);
    setRagErr(null);
    setRagAnswer(null);
    try {
      const res = await fetch(`${API_BASE}/query`, {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ query: ragQuestion.trim(), question: ragQuestion.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "RAG query failed");
      setRagAnswer(data.answer || data.response || JSON.stringify(data, null, 2));
    } catch (err: any) {
      setRagErr(err.message || "RAG query failed");
    } finally {
      setRagLoading(false);
    }
  };

  const handleRagUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ragFile) return;
    setRagMsg(null);
    setRagErr(null);
    try {
      const fd = new FormData();
      fd.append("file", ragFile);
      const res = await fetch(`${API_BASE}/documents/upload`, {
        method: "POST",
        headers: authHeaders(),
        body: fd,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Document upload failed");
      setRagMsg("Document uploaded & indexed to Qdrant!");
      setRagFile(null);
      await loadRagDocs();
    } catch (err: any) {
      setRagErr(err.message || "Document upload failed");
    }
  };

  const handleRagDelete = async (docId: string) => {
    setRagMsg(null);
    setRagErr(null);
    try {
      const res = await fetch(`${API_BASE}/documents/${docId}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Delete failed");
      setRagMsg("Document deleted.");
      await loadRagDocs();
    } catch (err: any) {
      setRagErr(err.message || "Delete failed");
    }
  };

  // Forgot Password (Candidate) + Admin Recruiter Password Reset state
  const [showForgot, setShowForgot] = useState(false);
  const [forgotEmail, setForgotEmail] = useState("");
  const [forgotToken, setForgotToken] = useState("");
  const [forgotNewPassword, setForgotNewPassword] = useState("");
  const [forgotMsg, setForgotMsg] = useState<string | null>(null);
  const [forgotErr, setForgotErr] = useState<string | null>(null);
  const [forgotLoading, setForgotLoading] = useState(false);

  const handleForgotRequest = async () => {
    setForgotMsg(null);
    setForgotErr(null);
    setForgotLoading(true);
    try {
      const res = await fetch(`${API_BASE}/auth/forgot-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: forgotEmail.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Failed to generate reset token");
      if (data.dev_reset_token) {
        setForgotToken(data.dev_reset_token);
        setForgotMsg(`Reset token generated (auto-filled below, valid 15 min).`);
      } else {
        setForgotMsg(data.message || "If a candidate account exists, a reset token has been generated.");
      }
    } catch (err: any) {
      setForgotErr(err.message || "Request failed");
    } finally {
      setForgotLoading(false);
    }
  };

  const handleForgotConfirm = async () => {
    setForgotMsg(null);
    setForgotErr(null);
    setForgotLoading(true);
    try {
      const res = await fetch(`${API_BASE}/auth/reset-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: forgotToken.trim(), new_password: forgotNewPassword }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Password reset failed");
      setForgotMsg("Password reset successful! You can now sign in with your new password.");
      setForgotNewPassword("");
      setForgotToken("");
    } catch (err: any) {
      setForgotErr(err.message || "Reset failed");
    } finally {
      setForgotLoading(false);
    }
  };

  const handleAdminResetRecruiterPassword = async (userId: string, email: string) => {
    const newPassword = window.prompt(`Enter a new temporary password for ${email} (min 6 characters):`);
    if (!newPassword) return;
    if (newPassword.length < 6) {
      setTeamErr("Password must be at least 6 characters.");
      return;
    }
    setTeamMsg(null);
    setTeamErr(null);
    try {
      const res = await fetch(`${API_BASE}/auth/recruiters/${userId}/reset-password`, {
        method: "PATCH",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ new_password: newPassword }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Failed to reset password");
      setTeamMsg(`Password reset successfully for ${email}`);
      await loadTeamAndAudit();
    } catch (err: any) {
      setTeamErr(err.message || "Failed to reset password");
    }
  };

  // Semantic candidate search state
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<CandidateSearchResult[]>(
    []
  );
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    fetchJobs();
  }, []);

  useEffect(() => {
    if (activeTab === "recruiter" && leaderboardJobId && (authUser?.role === "recruiter" || authUser?.role === "admin")) {
      fetchLeaderboard(leaderboardJobId);
    }
  }, [activeTab, leaderboardJobId]);


  const handleDeleteCandidate = async (evaluationId: string, candidateName: string) => {
    if (!confirm(`Delete "${candidateName}" from the leaderboard? This action cannot be undone.`)) return;
    try {
      const res = await fetch(`${API_BASE}/ats/evaluations/${evaluationId}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Failed to delete candidate" }));
        throw new Error(err.detail || "Failed to delete candidate");
      }
      setLeaderboard((prev) => prev.filter((item) => item.evaluation_id !== evaluationId));
      if (typeof fetchAuditLogs === "function") fetchAuditLogs();
    } catch (e: any) {
      alert(e.message || "Error deleting candidate");
    }
  };

  const fetchJobs = async () => {
    try {
      const res = await fetch(`${API_BASE}/ats/jobs`);
      if (res.ok) {
        const data = await res.json();
        const list = Array.isArray(data) ? data : data.jobs || [];
        setJobs(list);
        if (list.length > 0) {
          if (!selectedJobId) setSelectedJobId(list[0].id);
          if (!leaderboardJobId) setLeaderboardJobId(list[0].id);
        }
      }
    } catch (e) {
      console.warn("Could not fetch ATS jobs:", e);
    }
  };


  // Delete Job & Bullet Rewriter states
  const [deletingJob, setDeletingJob] = useState(false);
  const [togglingJob, setTogglingJob] = useState(false);

  const handleToggleJobStatus = async (jobId: string) => {
    if (!jobId) return;
    setTogglingJob(true);
    try {
      const token = authToken || (typeof window !== "undefined" ? sessionStorage.getItem("ats_token") : null);
      const res = await fetch(`${API_BASE}/ats/jobs/${jobId}/toggle-status`, {
        method: "PATCH",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to update job status");
      }
      await fetchJobs?.();
    } catch (e: any) {
      alert(e.message || "Error updating job status");
    } finally {
      setTogglingJob(false);
    }
  };
  const [bulletInput, setBulletInput] = useState("");
  const [rewrittenBullet, setRewrittenBullet] = useState<string | null>(null);
  const [rewriting, setRewriting] = useState(false);
  const [rewriteError, setRewriteError] = useState<string | null>(null);
  const [rewrittenMap, setRewrittenMap] = useState<Record<number, string>>({});
  const [rewritingIdx, setRewritingIdx] = useState<number | null>(null);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  const handleCopyBullet = async (idx: number, bulletText: string) => {
    try {
      await navigator.clipboard.writeText(bulletText);
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx((prev) => (prev === idx ? null : prev)), 2000);
    } catch {
      alert("Could not copy text. Please copy manually.");
    }
  };

  const handleDeleteJob = async (jobId: string) => {
    if (!jobId) return;
    const confirmed = window.confirm("Are you sure you want to delete this job posting?");
    if (!confirmed) return;
    setDeletingJob(true);
    try {
      const res = await fetch(`${API_BASE}/ats/jobs/${jobId}`, { method: "DELETE", headers: authHeaders() });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to delete job");
      }
      await fetchJobs();
      setLeaderboard([]);
    } catch (e: any) {
      alert(e.message || "Error deleting job");
    } finally {
      setDeletingJob(false);
    }
  };


  const handleRewriteAutoBullet = async (idx: number, bulletText: string) => {
    const rId = evaluation?.resume_id || "";
    const jId = evaluation?.job_id || leaderboardJobId || selectedJobId || "";
    if (!rId || !jId) return;
    setRewritingIdx(idx);
    try {
      const res = await fetch(`${API_BASE}/ats/rewrite-bullet`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          resume_id: rId,
          job_id: jId,
          original_bullet: bulletText,
        }),
      });
      if (!res.ok) throw new Error("Failed to rewrite bullet");
      const data = await res.json();
      setRewrittenMap((prev) => ({
        ...prev,
        [idx]: data.rewritten_bullet || data.improved_bullet || "",
      }));
    } catch {
      setRewrittenMap((prev) => ({
        ...prev,
        [idx]: "Could not rewrite right now. Please try again.",
      }));
    } finally {
      setRewritingIdx(null);
    }
  };

  const handleRewriteBullet = async () => {
    if (!bulletInput.trim()) return;
    const rId = evaluation?.resume_id || "";
    const jId = evaluation?.job_id || leaderboardJobId || selectedJobId || "";
    if (!rId || !jId) {
      setRewriteError("Please run an evaluation first so the resume and job are linked.");
      return;
    }
    setRewriting(true);
    setRewriteError(null);
    setRewrittenBullet(null);
    try {
      const res = await fetch(`${API_BASE}/ats/rewrite-bullet`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          resume_id: rId,
          job_id: jId,
          original_bullet: bulletInput.trim(),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to rewrite bullet");
      }
      const data = await res.json();
      setRewrittenBullet(data.rewritten_bullet || data.improved_bullet || JSON.stringify(data));
    } catch (e: any) {
      setRewriteError(e.message || "Error rewriting bullet");
    } finally {
      setRewriting(false);
    }
  };

  const fetchLeaderboard = async (jobId: string) => {
    if (!jobId) return;
    setLoadingLeaderboard(true);
    try {
      const res = await fetch(`${API_BASE}/ats/jobs/${jobId}/leaderboard`, { headers: authHeaders() });
      if (res.ok) {
        const data = await res.json();
        setLeaderboard(Array.isArray(data) ? data : []);
      }
    } catch (e) {
      console.warn("Could not fetch leaderboard:", e);
    } finally {
      setLoadingLeaderboard(false);
    }
  };

  const handleSemanticSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    setStatusMsg("");
    try {
      const res = await fetch(`${API_BASE}/ats/search-candidates`, {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ query: searchQuery.trim(), top_k: 5 }),
      });
      if (res.ok) {
        const data = await res.json();
        setSearchResults(Array.isArray(data) ? data : []);
      } else {
        setStatusMsg(`Search failed: ${res.statusText}`);
      }
    } catch (err: any) {
      setStatusMsg(`Search error: ${err.message}`);
    } finally {
      setSearching(false);
    }
  };

  const handleCreateJob = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!jobTitle.trim()) return;
    if (jdMode === "text" && !jobDesc.trim()) return;
    if (jdMode === "upload" && !jdFile) return;

    setLoading(true);
    setStatusMsg("");
    try {
      let res: Response;
      if (jdMode === "text") {
        res = await fetch(`${API_BASE}/ats/jobs`, {
          method: "POST",
          headers: authHeaders({ "Content-Type": "application/json" }),
          body: JSON.stringify({
            title: jobTitle.trim(),
            description: jobDesc.trim(),
            required_skills: jobSkills
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
          }),
        });
      } else {
        const formData = new FormData();
        formData.append("title", jobTitle.trim());
        formData.append("required_skills", jobSkills);
        formData.append("file", jdFile!);
        res = await fetch(`${API_BASE}/ats/jobs/upload`, {
          method: "POST",
          headers: authHeaders(),
          body: formData,
        });
      }

      if (res.ok) {
        const createdJob: JobItem = await res.json();
        setStatusMsg(`Job "${createdJob.title}" published successfully!`);
        setJobTitle("");
        setJobSkills("");
        setJobDesc("");
        setJdFile(null);

        await fetchJobs();
        if (createdJob?.id) {
          setSelectedJobId(createdJob.id);
          setLeaderboardJobId(createdJob.id);
          fetchLeaderboard(createdJob.id);
        }
        setSearchQuery(createdJob.title);
      } else {
        const errText = await res.text();
        setStatusMsg(`Error creating job: ${errText || res.statusText}`);
      }
    } catch (err: any) {
      setStatusMsg(`Failed to connect to backend: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleEvaluate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedJobId || !file) return;
    setLoading(true);
    setEvaluation(null);
    setStatusMsg("");

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("job_id", selectedJobId);

      const res = await fetch(`${API_BASE}/ats/evaluate`, {
        method: "POST",
        body: formData,
      });

      if (res.ok) {
        const data = await res.json();
        setEvaluation(data);
        if (leaderboardJobId === selectedJobId) {
          fetchLeaderboard(selectedJobId);
        }
      } else {
        const errText = await res.text();
        setStatusMsg(`Evaluation failed: ${errText}`);
      }
    } catch (err: any) {
      setStatusMsg(`Error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const overallScore =
    evaluation?.scores?.overall_ats_score ??
    evaluation?.overall_score ??
    evaluation?.score;

  if (!authUser) {
    return (
      <div className="min-h-screen bg-dark-950 text-slate-100 flex items-center justify-center p-6">
        <div className="w-full max-w-md rounded-2xl bg-dark-900 border border-slate-800 p-7 shadow-2xl space-y-6">
          <div className="text-center space-y-1.5">
            <div className="inline-flex items-center justify-center w-11 h-11 rounded-xl bg-indigo-500/15 border border-indigo-500/30 text-indigo-400 mb-1">
              <Shield className="w-5 h-5" />
            </div>
            <h1 className="text-xl font-bold text-white">Enterprise ATS Portal Sign In</h1>
            <p className="text-xs text-slate-400">
              {authMode === "login"
                ? "Sign in to access your Candidate Portal or Recruiter Dashboard."
                : "Create a candidate account to evaluate your CV and get smart bullet rewrites."}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-dark-950 border border-slate-800">
            <button
              type="button"
              onClick={() => { setAuthMode("login"); setAuthError(null); }}
              className={`py-2 rounded-lg text-xs font-medium transition ${
                authMode === "login" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => { setAuthMode("register"); setAuthError(null); }}
              className={`py-2 rounded-lg text-xs font-medium transition ${
                authMode === "register" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Candidate Sign Up
            </button>
          </div>

          <form onSubmit={handleAuthSubmit} className="space-y-4">
            {authMode === "register" && (
              <div className="space-y-1">
                <label className="text-xs text-slate-300 font-medium">Full Name</label>
                <input
                  type="text"
                  required
                  value={authName}
                  onChange={(e) => setAuthName(e.target.value)}
                  placeholder="e.g. Hamid Majeed"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-dark-950 border border-slate-700 text-sm text-white focus:outline-none focus:border-indigo-500"
                />
              </div>
            )}

            <div className="space-y-1">
              <label className="text-xs text-slate-300 font-medium">Email</label>
              <input
                type="email"
                required
                value={authEmail}
                onChange={(e) => setAuthEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full px-3.5 py-2.5 rounded-xl bg-dark-950 border border-slate-700 text-sm text-white focus:outline-none focus:border-indigo-500"
              />
            </div>

            <div className="space-y-1">
              <label className="text-xs text-slate-300 font-medium">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={authPassword}
                onChange={(e) => setAuthPassword(e.target.value)}
                placeholder="????????"
                className="w-full px-3.5 py-2.5 rounded-xl bg-dark-950 border border-slate-700 text-sm text-white focus:outline-none focus:border-indigo-500"
              />
            </div>

            {authError && (
              <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-400">
                {authError}
              </div>
            )}

            <button
              type="submit"
              disabled={authLoading}
              className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-semibold transition flex items-center justify-center gap-2"
            >
              <Lock className="w-4 h-4" />
              {authLoading ? "Please wait..." : authMode === "login" ? "Sign In" : "Create Candidate Account"}
            </button>
          </form>

          <div className="pt-3 border-t border-slate-800 text-[11px] text-slate-400 text-center space-y-1">
            <p>Public sign-ups are strictly assigned the <span className="text-emerald-400 font-semibold">candidate</span> role.</p>
            <button
              type="button"
              onClick={() => { setShowForgot(!showForgot); setForgotMsg(null); setForgotErr(null); }}
              className="text-indigo-400 hover:text-indigo-300 underline text-[11px] pt-1"
            >
              {showForgot ? "Hide Forgot Password" : "Forgot Password? (Candidate Reset)"}
            </button>
            {showForgot && (
              <div className="mt-3 p-3 rounded-xl bg-dark-950 border border-slate-800 text-left space-y-2">
                <p className="text-[11px] text-slate-300 font-medium">Reset Candidate Password</p>
                <div className="flex gap-1.5">
                  <input
                    type="email"
                    value={forgotEmail}
                    onChange={(e) => setForgotEmail(e.target.value)}
                    placeholder="Candidate email"
                    className="flex-1 px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
                  />
                  <button
                    type="button"
                    onClick={handleForgotRequest}
                    disabled={forgotLoading || !forgotEmail.trim()}
                    className="px-2.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-[11px] text-white"
                  >
                    Get Token
                  </button>
                </div>
                <input
                  type="text"
                  value={forgotToken}
                  onChange={(e) => setForgotToken(e.target.value)}
                  placeholder="Reset token"
                  className="w-full px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
                />
                <input
                  type="password"
                  value={forgotNewPassword}
                  onChange={(e) => setForgotNewPassword(e.target.value)}
                  placeholder="New password (min 6 chars)"
                  className="w-full px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
                />
                <button
                  type="button"
                  onClick={handleForgotConfirm}
                  disabled={forgotLoading || !forgotToken.trim() || forgotNewPassword.length < 6}
                  className="w-full py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-[11px] font-semibold text-white"
                >
                  Confirm New Password
                </button>
                {forgotMsg && <p className="text-[11px] text-emerald-400">{forgotMsg}</p>}
                {forgotErr && <p className="text-[11px] text-red-400">{forgotErr}</p>}
              </div>
            )}
            
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-dark-950 text-slate-100 flex flex-col">
      {/* Header */}
      <header className="h-14 border-b border-slate-800/80 bg-dark-900/80 backdrop-blur-md px-6 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className="p-1.5 rounded-lg bg-indigo-600 text-white">
            <Briefcase className="w-5 h-5" />
          </div>
          <h1 className="text-sm font-bold flex items-center space-x-2">
            <span>Enterprise ATS Portal</span>
            <span className="px-2 py-0.5 rounded-full text-[10px] bg-indigo-500/10 text-indigo-300 border border-indigo-500/30">
              Multi-Agent CRAG
            </span>
          </h1>
        </div>

                {(authUser?.role === "admin" || authUser?.role === "recruiter") && (
          <button
            type="button"
            onClick={() => window.location.href = "/rag"}
            className="flex items-center space-x-2 text-xs text-slate-400 hover:text-white transition"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Open RAG Assistant</span>
          </button>
        )}
      </header>

      {/* Main Content */}
      <main className="max-w-6xl w-full mx-auto p-6 space-y-6">
        {/* Tabs */}
        <div className="flex space-x-2 border-b border-slate-800 pb-3">
          {authUser?.role === "candidate" && (
          <button
            onClick={() => setActiveTab("candidate")}
            className={`flex items-center space-x-2 px-4 py-2 rounded-xl text-xs font-medium transition cursor-pointer ${
              activeTab === "candidate"
                ? "bg-indigo-600 text-white"
                : "bg-slate-900 text-slate-400 hover:text-white"
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Candidate Portal</span>
          </button>
          )}
          {(authUser?.role === "recruiter" || authUser?.role === "admin") && (
          <>
          <button
            onClick={() => setActiveTab("recruiter")}
            className={`flex items-center space-x-2 px-4 py-2 rounded-xl text-xs font-medium transition cursor-pointer ${
              activeTab === "recruiter"
                ? "bg-indigo-600 text-white"
                : "bg-slate-900 text-slate-400 hover:text-white"
            }`}
          >
            <Users className="w-3.5 h-3.5" />
            <span>Recruiter Dashboard</span>
          </button>

          </>
          )}
          <div className="ml-auto flex items-center gap-2 pl-2">
            <span className="text-[11px] px-2.5 py-1 rounded-full border border-slate-700 bg-slate-900 text-slate-300">
              {authUser?.full_name} (<span className={authUser?.role === "admin" ? "text-purple-400 font-semibold" : authUser?.role === "recruiter" ? "text-amber-400 font-semibold" : "text-emerald-400 font-semibold"}>{authUser?.role}</span>)
            </span>
            <button type="button" onClick={handleLogout} className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 transition">
              <LogOut className="w-3.5 h-3.5" />
              <span>Logout</span>
            </button>
          </div>
        </div>

        {statusMsg && (
          <div className="p-3 rounded-xl bg-slate-900 border border-slate-700 text-xs text-slate-200 flex items-center space-x-2">
            <AlertCircle className="w-4 h-4 text-indigo-400 flex-shrink-0" />
            <span>{statusMsg}</span>
          </div>
        )}

        {activeTab === "rag" ? (
          <div className="space-y-6">
            <div className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-4">
              <div>
                <h2 className="text-base font-bold text-white">
                  {authUser?.role === "admin" ? "RAG Knowledge Base (Admin Full Access)" : "RAG Assistant (Recruiter Read-Only)"}
                </h2>
                <p className="text-xs text-slate-400">
                  {authUser?.role === "admin"
                    ? "Query, upload, and delete internal HR & company policy documents."
                    : "Ask questions across internal company documents. Upload & delete are restricted to Admin."}
                </p>
              </div>

              <form onSubmit={handleRagQuery} className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={ragQuestion}
                  onChange={(e) => setRagQuestion(e.target.value)}
                  placeholder="Ask a question about company policies, JDs, or HR docs..."
                  className="flex-1 px-4 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-white focus:outline-none focus:border-indigo-500"
                />
                <button
                  type="submit"
                  disabled={ragLoading}
                  className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-sm font-semibold text-white transition"
                >
                  {ragLoading ? "Searching..." : "Ask RAG"}
                </button>
              </form>

              {ragErr && (
                <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-400">{ragErr}</div>
              )}
              {ragMsg && (
                <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-400">{ragMsg}</div>
              )}
              {ragAnswer && (
                <div className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-200 whitespace-pre-wrap">
                  {ragAnswer}
                </div>
              )}
            </div>

            {authUser?.role === "admin" && (
              <div className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-4">
                <h3 className="text-sm font-semibold text-white">Upload Knowledge Base Document (Admin Only)</h3>
                <form onSubmit={handleRagUpload} className="flex flex-col sm:flex-row items-center gap-3">
                  <input
                    type="file"
                    accept=".pdf,.txt,.docx,.md"
                    onChange={(e) => setRagFile(e.target.files?.[0] || null)}
                    className="flex-1 text-xs text-slate-300 file:mr-3 file:py-2 file:px-4 file:rounded-lg file:border-0 file:bg-slate-800 file:text-slate-200 hover:file:bg-slate-700"
                  />
                  <button
                    type="submit"
                    disabled={!ragFile}
                    className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-semibold text-white transition"
                  >
                    Upload & Index
                  </button>
                </form>
              </div>
            )}

            <div className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Indexed Documents</h3>
                <button
                  type="button"
                  onClick={loadRagDocs}
                  className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] text-slate-200"
                >
                  Refresh
                </button>
              </div>
              <div className="space-y-2 max-h-60 overflow-y-auto">
                {ragDocs.map((doc: any, i: number) => (
                  <div key={doc.id || i} className="flex items-center justify-between p-2.5 rounded-xl bg-slate-950 border border-slate-800 text-xs">
                    <span className="text-slate-200 truncate">{doc.filename || doc.name || doc.title || doc.id}</span>
                    {authUser?.role === "admin" && doc.id && (
                      <button
                        type="button"
                        onClick={() => handleRagDelete(doc.id)}
                        className="px-2.5 py-1 rounded-lg bg-red-500/15 hover:bg-red-500/25 text-red-400 border border-red-500/30 text-[11px]"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                ))}
                {ragDocs.length === 0 && (
                  <p className="text-xs text-slate-500 text-center py-4">No indexed documents found.</p>
                )}
              </div>
            </div>
          </div>
        ) : activeTab === "candidate" ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Upload & Evaluate Form */}
            <form
              onSubmit={handleEvaluate}
              className="lg:col-span-4 p-5 rounded-2xl bg-dark-900 border border-slate-800 space-y-4"
            >
              <h2 className="text-sm font-semibold">
                Evaluate Resume Against Job
              </h2>

              <div className="space-y-1.5">
                <label className="text-xs text-slate-400">
                  Select Job Posting
                </label>
                <select
                  value={selectedJobId}
                  onChange={(e) => setSelectedJobId(e.target.value)}
                  className="w-full p-2.5 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-200"
                >
                  {jobs.length === 0 ? (
                    <option value="">
                      No jobs found (add one in Recruiter tab)
                    </option>
                  ) : (
                    jobs.map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.title}
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs text-slate-400">
                  Upload Resume (PDF / DOCX / TXT)
                </label>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                  className="w-full p-2 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-300"
                />
              </div>

              <button
                type="submit"
                disabled={loading || !selectedJobId || !file}
                className="w-full flex items-center justify-center space-x-2 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-xs font-medium transition cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5" />
                <span>{loading ? "Evaluating..." : "Run ATS Evaluation"}</span>
              </button>
            </form>

            {/* Evaluation Results Dashboard */}
            <div className="lg:col-span-8 p-5 rounded-2xl bg-dark-900 border border-slate-800 space-y-5">
              <h2 className="text-sm font-semibold">Evaluation Results</h2>

              {!evaluation ? (
                <p className="text-xs text-slate-400">
                  Job select karein aur resume upload karke evaluation results
                  yahan dekhein.
                </p>
              ) : (
                <div className="space-y-5">
                  {/* Top Summary & Overall Score */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-xl bg-dark-950 border border-slate-800">
                    <div className="space-y-1">
                      <p className="text-[11px] uppercase tracking-wider text-slate-400">
                        Target Role: {evaluation.job_title || "N/A"}
                      </p>
                      <h3 className="text-base font-bold text-slate-100">
                        {evaluation.candidate_name || "Candidate"}
                      </h3>
                      {evaluation.ai_gap_analysis && (
                        <p className="text-xs text-slate-300 max-w-xl">
                          {evaluation.ai_gap_analysis}
                        </p>
                      )}
                    </div>
                    <div className="flex flex-col items-end justify-center px-4 py-2 rounded-xl bg-slate-900 border border-slate-800 shrink-0">
                      <span className="text-[10px] uppercase tracking-wider text-slate-400">
                        Overall ATS Score
                      </span>
                      <span className="text-2xl font-extrabold text-emerald-400">
                        {overallScore ?? "N/A"}%
                      </span>
                    </div>
                  </div>

                  {/* Score Breakdown Bars */}
                  {evaluation.scores && (
                    <div className="p-4 rounded-xl bg-dark-950 border border-slate-800 space-y-3">
                      <h3 className="text-xs font-semibold text-slate-200 uppercase tracking-wider">
                        Score Breakdown
                      </h3>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <ScoreBar
                          label="Keyword & Skill Match"
                          value={evaluation.scores.keyword_skill_score}
                          colorClass="bg-emerald-500"
                        />
                        <ScoreBar
                          label="Formatting & Structure"
                          value={evaluation.scores.formatting_structure_score}
                          colorClass="bg-indigo-500"
                        />
                        <ScoreBar
                          label="Semantic Experience"
                          value={evaluation.scores.semantic_experience_score}
                          colorClass="bg-amber-500"
                        />
                        <ScoreBar
                          label="Impact & Metrics"
                          value={evaluation.scores.impact_metrics_score}
                          colorClass="bg-cyan-500"
                        />
                      </div>
                    </div>
                  )}

                  {/* Matched & Missing Skills */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="p-4 rounded-xl bg-dark-950 border border-slate-800 space-y-2.5">
                      <div className="flex items-center space-x-1.5 text-xs font-semibold text-emerald-400">
                        <CheckCircle2 className="w-4 h-4" />
                        <span>
                          Matched Skills ({evaluation.matched_skills?.length || 0})
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {evaluation.matched_skills?.length ? (
                          evaluation.matched_skills.map((skill) => (
                            <span
                              key={skill}
                              className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-emerald-500/10 text-emerald-300 border border-emerald-500/30"
                            >
                              {skill}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-slate-500">None</span>
                        )}
                      </div>
                    </div>

                    <div className="p-4 rounded-xl bg-dark-950 border border-slate-800 space-y-2.5">
                      <div className="flex items-center space-x-1.5 text-xs font-semibold text-rose-400">
                        <XCircle className="w-4 h-4" />
                        <span>
                          Missing Skills ({evaluation.missing_skills?.length || 0})
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {evaluation.missing_skills?.length ? (
                          evaluation.missing_skills.map((skill) => (
                            <span
                              key={skill}
                              className="px-2.5 py-1 rounded-full text-[11px] font-medium bg-rose-500/10 text-rose-300 border border-rose-500/30"
                            >
                              {skill}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-slate-500">
                            No missing skills detected
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Formatting Audit */}
                  {evaluation.formatting_audit && (
                    <div className="p-4 rounded-xl bg-dark-950 border border-slate-800 space-y-3">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-1.5 text-xs font-semibold text-indigo-300">
                          <ShieldCheck className="w-4 h-4" />
                          <span>Formatting Audit</span>
                        </div>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                            evaluation.formatting_audit.is_ats_readable
                              ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
                              : "bg-rose-500/10 text-rose-300 border-rose-500/30"
                          }`}
                        >
                          {evaluation.formatting_audit.is_ats_readable
                            ? "ATS Readable"
                            : "Needs Formatting Fix"}
                        </span>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                        <div>
                          <span className="text-slate-400 block mb-1">
                            Detected Sections
                          </span>
                          <div className="flex flex-wrap gap-1.5">
                            {evaluation.formatting_audit.detected_sections?.map(
                              (sec) => (
                                <span
                                  key={sec}
                                  className="px-2 py-0.5 rounded-md bg-slate-800 text-slate-200 capitalize text-[11px]"
                                >
                                  {sec}
                                </span>
                              )
                            )}
                          </div>
                        </div>

                        <div>
                          <span className="text-slate-400 block mb-1">
                            Bullet Quantification
                          </span>
                          <p className="text-slate-200 font-medium">
                            {evaluation.formatting_audit
                              .quantified_bullets_count ?? 0}{" "}
                            /{" "}
                            {evaluation.formatting_audit.total_bullets_count ??
                              0}{" "}
                            bullets include measurable metrics
                          </p>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Improvement Suggestions */}
                  {evaluation.improvement_suggestions &&
                    evaluation.improvement_suggestions.length > 0 && (
                      <div className="p-4 rounded-xl bg-dark-950 border border-slate-800 space-y-2">
                        <div className="flex items-center space-x-1.5 text-xs font-semibold text-amber-400">
                          <Lightbulb className="w-4 h-4" />
                          <span>Improvement Suggestions</span>
                        </div>
                        <ul className="list-disc list-inside space-y-1 text-xs text-slate-300">
                          {evaluation.improvement_suggestions.map(
                            (item, idx) => (
                              <li key={idx}>{item}</li>
                            )
                          )}
                        </ul>
                      </div>
                    )}

                  {/* Smart Auto-Detected Bullet Audit & One-Click Rewriter */}
                  <div className="p-4 rounded-xl bg-dark-950 border border-slate-800 space-y-3">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-1.5 text-xs font-semibold text-indigo-400">
                        <Wand2 className="w-4 h-4" />
                        <span>Smart Bullet Audit & One-Click Rewrite</span>
                      </div>
                      {(!evaluation.bullet_audit || evaluation.bullet_audit.length === 0) ? (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                          All Strong
                        </span>
                      ) : (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          {evaluation.bullet_audit.length} Flagged
                        </span>
                      )}
                    </div>

                    {(!evaluation.bullet_audit || evaluation.bullet_audit.length === 0) ? (
                      <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300">
                        All detected resume bullets look strong, action-driven, and well-structured! No rewrites needed.
                      </div>
                    ) : (
                      <div className="space-y-3">
                        {evaluation.bullet_audit.map((item, idx) => (
                          <div
                            key={idx}
                            className="p-3 rounded-lg bg-dark-900 border border-slate-800 space-y-2"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span
                                className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${
                                  item.severity === "weak_bullet"
                                    ? "bg-red-500/15 text-red-400 border-red-500/30"
                                    : "bg-amber-500/15 text-amber-300 border-amber-500/30"
                                }`}
                              >
                                {item.severity === "weak_bullet"
                                  ? "Weak Bullet (Full Rewrite)"
                                  : "Minor Polish (Word/Metric Fix)"}
                              </span>
                              <button
                                type="button"
                                onClick={() => handleRewriteAutoBullet(idx, item.bullet)}
                                disabled={rewritingIdx === idx}
                                className="px-3 py-1 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-[11px] font-medium transition"
                              >
                                {rewritingIdx === idx ? "Rewriting..." : "Rewrite"}
                              </button>
                            </div>
                            <p className="text-xs text-slate-200">&ldquo;{item.bullet}&rdquo;</p>
                            <p className="text-[11px] text-slate-400">
                              <span className="text-slate-300 font-medium">Why:</span> {item.reason}
                            </p>
                            {rewrittenMap[idx] && (
                              <div className="p-2.5 rounded-md bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-200 space-y-0.5">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-semibold text-emerald-400 text-[11px]">
                                    Improved Version:
                                  </span>
                                  <button
                                    type="button"
                                    onClick={() => handleCopyBullet(idx, rewrittenMap[idx])}
                                    className="flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 text-[10px] font-medium transition"
                                  >
                                    {copiedIdx === idx ? (
                                      <>
                                        <Check className="w-3 h-3" />
                                        Copied!
                                      </>
                                    ) : (
                                      <>
                                        <Copy className="w-3 h-3" />
                                        Copy
                                      </>
                                    )}
                                  </button>
                                </div>
                                <p>{rewrittenMap[idx]}</p>
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Evidence Citations */}
                  {evaluation.evidence_citations &&
                    evaluation.evidence_citations.length > 0 && (
                      <div className="p-4 rounded-xl bg-dark-950 border border-slate-800 space-y-3">
                        <div className="flex items-center space-x-1.5 text-xs font-semibold text-cyan-400">
                          <Quote className="w-4 h-4" />
                          <span>Evidence Citations (RAG Chunks)</span>
                        </div>
                        <div className="space-y-2.5">
                          {evaluation.evidence_citations.map((cite, idx) => (
                            <div
                              key={idx}
                              className="p-3 rounded-lg bg-slate-900/80 border border-slate-800 space-y-1.5"
                            >
                              <div className="flex items-center justify-between text-[11px]">
                                <span className="font-medium text-indigo-300">
                                  Chunk #{cite.chunk_index}
                                </span>
                                <span className="px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/30">
                                  Similarity: {cite.similarity_score}
                                </span>
                              </div>
                              <p className="text-[11px] text-slate-300 whitespace-pre-wrap leading-relaxed">
                                {cite.snippet.trim()}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                </div>
              )}
            </div>
          </div>
        ) : (
          /* Recruiter Dashboard */
          <div className="space-y-6">
            {/* Team & Access Management (Admin Only) */}
            {authUser?.role === "admin" && (
              <div className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-5">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold text-white">Team &amp; Access Management</h2>
                    <p className="text-xs text-slate-400">
                      Add recruiters, reset temporary passwords, and revoke/restore access in 1 click.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={loadTeamAndAudit}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] font-medium text-slate-200 self-start sm:self-auto"
                  >
                    Refresh Team
                  </button>
                </div>

                {teamErr && (
                  <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-400">
                    {teamErr}
                  </div>
                )}
                {teamMsg && (
                  <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-400">
                    {teamMsg}
                  </div>
                )}

                <form onSubmit={handleCreateRecruiter} className="grid grid-cols-1 md:grid-cols-4 gap-2.5">
                  <input
                    type="text"
                    required
                    value={newRecName}
                    onChange={(e) => setNewRecName(e.target.value)}
                    placeholder="Full Name (e.g. Sara Ahmed)"
                    className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                  <input
                    type="email"
                    required
                    value={newRecEmail}
                    onChange={(e) => setNewRecEmail(e.target.value)}
                    placeholder="Email (e.g. sara@enterpriseats.com)"
                    className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={newRecPassword}
                    onChange={(e) => setNewRecPassword(e.target.value)}
                    placeholder="Temp Password (min 6 chars)"
                    className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-xs text-white focus:outline-none focus:border-indigo-500"
                  />
                  <button
                    type="submit"
                    className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white transition"
                  >
                    + Add New Recruiter
                  </button>
                </form>

                <div className="space-y-2">
                  {(recruiters || []).map((rec: any) => (
                    <div
                      key={rec.id}
                      className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3 rounded-xl bg-slate-950 border border-slate-800"
                    >
                      <div className="space-y-0.5 min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-semibold text-white truncate">{rec.full_name}</span>
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                            {rec.role}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                              rec.is_active
                                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                                : "bg-red-500/15 text-red-300 border-red-500/30"
                            }`}
                          >
                            {rec.is_active ? "Active" : "Revoked"}
                          </span>
                        </div>
                        <p className="text-[11px] text-slate-400 truncate">
                          {rec.email}
                          {rec.created_by ? ` ? Added by: ${rec.created_by}` : ""}
                        </p>
                      </div>

                      {rec.id !== authUser?.id && rec.role === "recruiter" && (
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            type="button"
                            onClick={() => handleAdminResetRecruiterPassword(rec.id, rec.email)}
                            className="px-2.5 py-1.5 rounded-lg text-[11px] font-medium bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 transition"
                          >
                            Reset PW
                          </button>
                          <button
                            type="button"
                            onClick={() => handleToggleRecruiterStatus(rec.id, rec.is_active)}
                            className={`px-2.5 py-1.5 rounded-lg text-[11px] font-medium border transition ${
                              rec.is_active
                                ? "bg-red-500/15 hover:bg-red-500/25 text-red-300 border-red-500/30"
                                : "bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border-emerald-500/30"
                            }`}
                          >
                            {rec.is_active ? "Revoke Access" : "Restore"}
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                  {(!recruiters || recruiters.length === 0) && (
                    <p className="text-xs text-slate-500 text-center py-3">No recruiters found.</p>
                  )}
                </div>

                <div className="pt-3 border-t border-slate-800 space-y-2">
                  <h3 className="text-xs font-semibold text-slate-200">Audit Logs (Activity Trail)</h3>
                  <div className="max-h-48 overflow-y-auto space-y-1.5">
                    {(auditLogs || []).map((log: any, idx: number) => (
                      <div key={log.id || idx} className="p-2 rounded-lg bg-slate-950 border border-slate-800/80 text-[11px] flex items-center justify-between gap-2">
                        <span className="text-slate-300 truncate">
                          <span className="text-indigo-300 font-semibold">{log.action}</span> ? {log.details || log.actor_email}
                        </span>
                        <span className="text-slate-500 shrink-0 text-[10px]">
                          {log.actor_email}
                        </span>
                      </div>
                    ))}
                    {(!auditLogs || auditLogs.length === 0) && (
                      <p className="text-[11px] text-slate-500">No audit events yet.</p>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* Top Grid: Publish Job + Semantic Search */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              {/* Publish New Job Form */}
              <form
                onSubmit={handleCreateJob}
                className="lg:col-span-5 p-5 rounded-2xl bg-dark-900 border border-slate-800 space-y-4"
              >
                <h2 className="text-sm font-semibold">
                  Publish New Job Description
                </h2>

                <div className="space-y-1.5">
                  <label className="text-xs text-slate-400">Job Title</label>
                  <input
                    type="text"
                    value={jobTitle}
                    onChange={(e) => setJobTitle(e.target.value)}
                    placeholder="e.g. Senior AI Engineer"
                    className="w-full p-2.5 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-200"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs text-slate-400">
                    Required Skills (comma-separated)
                  </label>
                  <input
                    type="text"
                    value={jobSkills}
                    onChange={(e) => setJobSkills(e.target.value)}
                    placeholder="Python, FastAPI, LangGraph, Qdrant"
                    className="w-full p-2.5 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-200"
                  />
                </div>

                {/* Mode Toggle */}
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setJdMode("text")}
                    className={`flex-1 py-1.5 rounded-lg text-[11px] font-medium border transition cursor-pointer ${
                      jdMode === "text"
                        ? "bg-indigo-600/20 text-indigo-300 border-indigo-500/50"
                        : "bg-dark-950 text-slate-400 border-slate-800 hover:text-slate-200"
                    }`}
                  >
                    Enter Text
                  </button>
                  <button
                    type="button"
                    onClick={() => setJdMode("upload")}
                    className={`flex-1 py-1.5 rounded-lg text-[11px] font-medium border transition cursor-pointer ${
                      jdMode === "upload"
                        ? "bg-indigo-600/20 text-indigo-300 border-indigo-500/50"
                        : "bg-dark-950 text-slate-400 border-slate-800 hover:text-slate-200"
                    }`}
                  >
                    Upload Document
                  </button>
                </div>

                {jdMode === "text" ? (
                  <div className="space-y-1.5">
                    <label className="text-xs text-slate-400">
                      Job Description
                    </label>
                    <textarea
                      rows={4}
                      value={jobDesc}
                      onChange={(e) => setJobDesc(e.target.value)}
                      placeholder="Enter full job requirements..."
                      className="w-full p-2.5 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-200"
                    />
                  </div>
                ) : (
                  <div className="space-y-1.5">
                    <label className="text-xs text-slate-400">
                      Upload JD Document (PDF / DOCX / TXT)
                    </label>
                    <input
                      type="file"
                      accept=".pdf,.docx,.txt"
                      onChange={(e) => setJdFile(e.target.files?.[0] || null)}
                      className="w-full p-2 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-300"
                    />
                  </div>
                )}

                <button
                  type="submit"
                  disabled={
                    loading ||
                    !jobTitle.trim() ||
                    (jdMode === "text" ? !jobDesc.trim() : !jdFile)
                  }
                  className="flex items-center space-x-2 px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-xs font-medium transition cursor-pointer"
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{loading ? "Publishing..." : "Publish Job"}</span>
                </button>
              </form>

              {/* Semantic Candidate Search */}
              <div className="lg:col-span-7 p-5 rounded-2xl bg-dark-900 border border-slate-800 space-y-4">
                <div className="flex items-center space-x-2">
                  <Search className="w-4 h-4 text-cyan-400" />
                  <h2 className="text-sm font-semibold">
                    Semantic Candidate Search (Qdrant Vector Search)
                  </h2>
                </div>

                <form onSubmit={handleSemanticSearch} className="flex gap-2">
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="e.g. Python FastAPI LangGraph AI Engineer student"
                    className="flex-1 p-2.5 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-200"
                  />
                  <button
                    type="submit"
                    disabled={searching || !searchQuery.trim()}
                    className="flex items-center space-x-1.5 px-4 py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white text-xs font-medium transition cursor-pointer shrink-0"
                  >
                    <Search className="w-3.5 h-3.5" />
                    <span>{searching ? "Searching..." : "Search"}</span>
                  </button>
                </form>

                {searchResults.length > 0 ? (
                  <div className="space-y-3 max-h-[340px] overflow-y-auto pr-1">
                    {searchResults.map((c, idx) => (
                      <div
                        key={c.resume_id}
                        className="p-3.5 rounded-xl bg-dark-950 border border-slate-800 space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div>
                            <p className="text-xs font-bold text-slate-100">
                              #{idx + 1} {c.candidate_name}
                            </p>
                            <p className="text-[11px] text-slate-400">
                              {c.candidate_email || "No email"} ·{" "}
                              {c.experience_years} yrs exp
                            </p>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-cyan-500/10 text-cyan-300 border border-cyan-500/30">
                              Match: {c.semantic_match_score}%
                            </span>
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/10 text-emerald-300 border border-emerald-500/30">
                              ATS: {c.overall_ats_score}%
                            </span>
                          </div>
                        </div>

                        <p className="text-[11px] text-slate-400 line-clamp-2 whitespace-pre-wrap">
                          {c.evidence_snippet}
                        </p>

                        <div className="flex flex-wrap gap-1">
                          {c.skills.slice(0, 8).map((s) => (
                            <span
                              key={s}
                              className="px-2 py-0.5 rounded-md bg-slate-800/80 text-slate-300 text-[10px]"
                            >
                              {s}
                            </span>
                          ))}
                          {c.skills.length > 8 && (
                            <span className="px-2 py-0.5 text-[10px] text-slate-500">
                              +{c.skills.length - 8} more
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    Query likhein aur Search click karein taake Qdrant se top
                    matching candidates semantic similarity score ke saath rank
                    hon.
                  </p>
                )}
              </div>
            </div>

            {/* Candidate Leaderboard Table */}
            <div className="p-5 rounded-2xl bg-dark-900 border border-slate-800 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-center space-x-2">
                  <Trophy className="w-4 h-4 text-amber-400" />
                  <h2 className="text-sm font-semibold">
                    Candidate Leaderboard
                  </h2>
                </div>

                <div className="flex items-center gap-2">
                  <select
                    value={leaderboardJobId}
                    onChange={(e) => setLeaderboardJobId(e.target.value)}
                    className="p-2 rounded-xl bg-dark-950 border border-slate-800 text-xs text-slate-200"
                  >
                    {jobs.map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.title}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => fetchLeaderboard(leaderboardJobId)}
                    disabled={loadingLeaderboard || !leaderboardJobId}
                    className="flex items-center space-x-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 transition cursor-pointer"
                  >
                    <RefreshCw
                      className={`w-3.5 h-3.5 ${
                        loadingLeaderboard ? "animate-spin" : ""
                      }`}
                    />
                    <span>Refresh</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleToggleJobStatus(leaderboardJobId)}
                    disabled={!leaderboardJobId || togglingJob}
                    className="flex items-center space-x-1.5 px-3 py-2 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-400 hover:bg-amber-500/20 disabled:opacity-40 text-xs font-medium transition cursor-pointer"
                    title="Close or reopen selected job posting"
                  >
                    <span>
                      {togglingJob
                        ? "Updating..."
                        : jobs.find((j: any) => j.id === leaderboardJobId)?.is_active === false
                        ? "Reopen Job"
                        : "Close Job"}
                    </span>
                  </button>
                  {authUser?.role === "admin" && (
                    <button
                      type="button"
                      onClick={() => handleDeleteJob(leaderboardJobId)}
                      disabled={!leaderboardJobId || deletingJob}
                      className="flex items-center space-x-1.5 px-3 py-2 rounded-xl bg-red-500/10 border border-red-500/30 text-red-400 hover:bg-red-500/20 disabled:opacity-40 text-xs font-medium transition cursor-pointer"
                      title="Delete selected job posting (Admin only)"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>{deletingJob ? "Deleting..." : "Delete Job"}</span>
                    </button>
                  )}
                </div>
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-800">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="bg-dark-950 text-slate-400 border-b border-slate-800">
                      <th className="py-2.5 px-3 font-medium">Rank</th>
                      <th className="py-2.5 px-3 font-medium">Candidate</th>
                      <th className="py-2.5 px-3 font-medium">ATS Score</th>
                      <th className="py-2.5 px-3 font-medium">Semantic</th>
                      <th className="py-2.5 px-3 font-medium">Skills Match</th>
                      <th className="py-2.5 px-3 font-medium">Matched</th>
                      <th className="py-2.5 px-3 font-medium">Missing</th>
                      <th className="py-2.5 px-3 font-medium">Readable</th>
                      {authUser?.role === "admin" && (
                        <th className="py-2.5 px-3 font-medium text-right">Actions</th>
                      )}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {leaderboard.length === 0 ? (
                      <tr>
                        <td
                          colSpan={authUser?.role === "admin" ? 9 : 8}
                          className="py-6 text-center text-slate-500"
                        >
                          {loadingLeaderboard
                            ? "Loading leaderboard..."
                            : "No evaluations found for this job yet."}
                        </td>
                      </tr>
                    ) : (
                      leaderboard.map((row, idx) => (
                        <tr
                          key={row.evaluation_id}
                          className="hover:bg-slate-900/60 transition"
                        >
                          <td className="py-2.5 px-3 font-semibold text-slate-300">
                            #{idx + 1}
                          </td>
                          <td className="py-2.5 px-3">
                            <p className="font-semibold text-slate-100">
                              {row.candidate_name}
                            </p>
                            <p className="text-[10px] text-slate-400">
                              {row.candidate_email || "No email"}
                            </p>
                          </td>
                          <td className="py-2.5 px-3 font-bold text-emerald-400">
                            {row.overall_ats_score}%
                          </td>
                          <td className="py-2.5 px-3 text-amber-300">
                            {row.semantic_experience_score}%
                          </td>
                          <td className="py-2.5 px-3 text-slate-200">
                            {row.keyword_skill_score}%
                          </td>
                          <td className="py-2.5 px-3">
                            <div className="flex flex-wrap gap-1">
                              {row.matched_skills.map((s) => (
                                <span
                                  key={s}
                                  className="px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-300 border border-emerald-500/30 text-[10px]"
                                >
                                  {s}
                                </span>
                              ))}
                            </div>
                          </td>
                          <td className="py-2.5 px-3">
                            <div className="flex flex-wrap gap-1">
                              {row.missing_skills.length > 0 ? (
                                row.missing_skills.map((s) => (
                                  <span
                                    key={s}
                                    className="px-1.5 py-0.5 rounded bg-rose-500/10 text-rose-300 border border-rose-500/30 text-[10px]"
                                  >
                                    {s}
                                  </span>
                                ))
                              ) : (
                                <span className="text-slate-500">—</span>
                              )}
                            </div>
                          </td>
                          <td className="py-2.5 px-3">
                            {row.is_ats_readable ? (
                              <span className="text-emerald-400">Yes</span>
                            ) : (
                              <span className="text-rose-400">No</span>
                            )}
                          </td>
                                                  {authUser?.role === "admin" && (
                            <td className="py-2.5 px-3 text-right">
                              <button
                                type="button"
                                onClick={() => handleDeleteCandidate(row.evaluation_id, row.candidate_name)}
                                className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 hover:bg-red-500/20 text-[10px] font-medium transition cursor-pointer"
                                title="Delete candidate (Admin only)"
                              >
                                <Trash2 className="w-3 h-3" />
                                <span>Delete</span>
                              </button>
                            </td>
                          )}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}