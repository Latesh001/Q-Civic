import React from "react";

const STYLES: Record<string, string> = {
  Low: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300 border-emerald-300",
  Medium: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300 border-amber-300",
  High: "bg-orange-100 text-orange-800 dark:bg-orange-900/40 dark:text-orange-300 border-orange-300",
  Critical: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300 border-red-300 animate-pulse",
};

export const SeverityBadge: React.FC<{ level: string; score?: number }> = ({ level, score }) => {
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
        STYLES[level] || STYLES.Medium
      }`}
    >
      <span>{level}</span>
      {score !== undefined && <span className="opacity-80">({Math.round(score)})</span>}
    </span>
  );
};
