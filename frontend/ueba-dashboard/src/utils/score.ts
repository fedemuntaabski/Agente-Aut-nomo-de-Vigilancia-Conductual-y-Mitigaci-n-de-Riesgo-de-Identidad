import type { StatusType } from "../types";

/**
 * Derives StatusType from a trust score (higher score = safer).
 * 0-33  → CRITICAL
 * 34-65 → WARNING
 * 66-100 → NORMAL
 */
export function getScoreStatus(score: number): StatusType {
    if (score <= 33) return "CRITICAL";
    if (score <= 65) return "WARNING";
    return "NORMAL";
}

/**
 * Returns the semantic colour for a trust score value.
 * Used consistently in charts and badges.
 */
export function getScoreColor(score: number): string {
    if (score <= 33) return "#ef4444"; // red — critical (low trust)
    if (score <= 65) return "#eab308"; // amber — warning
    return "#22c55e"; // green — normal (high trust)
}

/**
 * Formats a numeric score as a display string (e.g. "87").
 */
export function formatScore(score: number): string {
    return Math.round(score).toString();
}
