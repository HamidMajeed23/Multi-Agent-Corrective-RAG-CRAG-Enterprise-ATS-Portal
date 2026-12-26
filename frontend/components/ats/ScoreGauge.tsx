"use client";

import React from "react";
import { ScoreBreakdown } from "@/types/ats";

interface ScoreGaugeProps {
  scores: ScoreBreakdown;
}

export default function ScoreGauge({ scores }: ScoreGaugeProps) {
  const score = Math.round(scores.overall_ats_score);
  const radius = 54;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;

  const getScoreColor = (val: number) => {
    if (val >= 75) return "text-emerald-400 stroke-emerald-400";
    if (val >= 50) return "text-amber-400 stroke-amber-400";
    return "text-rose-400 stroke-rose-400";
  };

  const pillars = [
    {
      label: "Semantic Experience Match (40%)",
      value: scores.semantic_experience_score,
      barColor: "bg-indigo-500",
    },
    {
      label: "Hard Skills & Keywords (35%)",
      value: scores.keyword_skill_score,
      barColor: "bg-emerald-500",
    },
    {
      label: "Quantified Impact Metrics (15%)",
      value: scores.impact_metrics_score,
      barColor: "bg-amber-500",
    },
    {
      label: "ATS Formatting & Structure (10%)",
      value: scores.formatting_structure_score,
      barColor: "bg-cyan-500",
    },
  ];

  return (
    <div className="bg-slate-900 border border-slate-800 rounded-xl p-6 flex flex-col md:flex-row items-center gap-8">
      {/* Radial Gauge */}
      <div className="relative flex items-center justify-center w-36 h-36 shrink-0">
        <svg className="w-36 h-36 -rotate-90" viewBox="0 0 128 128">
          <circle
            cx="64"
            cy="64"
            r={radius}
            strokeWidth="10"
            className="stroke-slate-800 fill-none"
          />
          <circle
            cx="64"
            cy="64"
            r={radius}
            strokeWidth="10"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            strokeLinecap="round"
            className={`fill-none transition-all duration-700 ${getScoreColor(score)}`}
          />
        </svg>
        <div className="absolute flex flex-col items-center">
          <span className={`text-3xl font-bold ${getScoreColor(score).split(" ")[0]}`}>
            {score}
          </span>
          <span className="text-xs text-slate-400 uppercase tracking-wider">
            ATS Score
          </span>
        </div>
      </div>

      {/* Deterministic Breakdown Bars */}
      <div className="flex-1 w-full space-y-3">
        <h3 className="text-sm font-semibold text-slate-300 uppercase tracking-wider">
          Deterministic Score Breakdown
        </h3>
        {pillars.map((p) => (
          <div key={p.label}>
            <div className="flex justify-between text-xs text-slate-300 mb-1">
              <span>{p.label}</span>
              <span className="font-mono font-semibold">{p.value.toFixed(1)}%</span>
            </div>
            <div className="w-full h-2 bg-slate-800 rounded-full overflow-hidden">
              <div
                className={`h-full ${p.barColor} transition-all duration-500`}
                style={{ width: `${Math.min(100, Math.max(0, p.value))}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}