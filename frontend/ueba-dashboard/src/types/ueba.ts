import type { StatusType } from "./index";

// ─── Core literals ────────────────────────────────────────────────────────────

export type AlertSeverity = "Baja" | "Media" | "Alta" | "Crítica";
export type AlertStatus = "Nueva" | "Investigando" | "Resuelta";
export type UserTrend = "up" | "down" | "stable";
export type AgentEventType =
    | "login"
    | "process"
    | "file_access"
    | "network"
    | "usb"
    | "location"
    | "auth_fail";
export type ThresholdAction = "none" | "alert" | "notify" | "restrict" | "block";
export type ModelStatus = "active" | "training" | "pending";
export type AdminActionType = "force_review" | "reset_score" | "mark_false_positive";

// ─── User ────────────────────────────────────────────────────────────────────

/** A monitored user with their current risk posture */
export interface UserRiskItem {
    id: string;
    name: string;
    username: string;
    email: string;
    department: string;
    /** Trust score 0-100: HIGHER = safer, LOWER = riskier */
    score: number;
    status: StatusType;
    lastActivity: string;
    trend: UserTrend;
    /** Mini score history for sparkline in table (7 data points) */
    sparkline: number[];
}

// ─── Score history ────────────────────────────────────────────────────────────

export interface ScoreHistory {
    /** Display label (e.g. "Lun", "14 Jun") */
    label: string;
    /** Trust score at this point (0-100) */
    value: number;
    /** ISO 8601 timestamp */
    timestamp: string;
}

// ─── Agent events ─────────────────────────────────────────────────────────────

export interface AgentEvent {
    id: string;
    /** ISO 8601 timestamp */
    timestamp: string;
    type: AgentEventType;
    description: string;
    /** Score impact (negative = reduces trust score, increases risk) */
    impact: number;
    device?: string;
    location?: string;
}

// ─── Alerts ───────────────────────────────────────────────────────────────────

export interface AlertItem {
    id: string;
    /** FK → UserRiskItem.id */
    userId: string;
    /** Display name */
    user: string;
    /** Display date string */
    date: string;
    event: string;
    severity: AlertSeverity;
    status: AlertStatus;
    /** Trust score at the moment the alert was generated */
    scoreAtTime: number;
    actionTaken?: string;
    details?: string;
}

// ─── User detail ──────────────────────────────────────────────────────────────

export interface UserDetailRecord {
    id: string;
    name: string;
    username: string;
    email: string;
    role: string;
    primaryDevice: string;
    /** ISO 8601 or display string */
    lastConnection: string;
    department: string;
    /** Trust score 0-100 */
    score: number;
    status: StatusType;
    trend: UserTrend;
    /** Ordered time-series score history */
    history: ScoreHistory[];
    /** Recent activity events timeline */
    recentEvents: AgentEvent[];
    /** Alert history for this user */
    alertHistory: AlertItem[];
    /** Key risk factors driving the score */
    scoreExplanation: string[];
}

// ─── Admin actions ────────────────────────────────────────────────────────────

export interface AdminAction {
    type: AdminActionType;
    userId: string;
    timestamp: string;
    adminNote?: string;
}

// ─── Real-time events (Socket.IO mock) ───────────────────────────────────────

export interface RealtimeAlertEvent {
    id: string;
    userId: string;
    user: string;
    event: string;
    severity: AlertSeverity;
    timestamp: string;
}

// ─── Dashboard ───────────────────────────────────────────────────────────────

export interface DashboardSummaryMetric {
    id: string;
    label: string;
    value: string;
    description?: string;
    trend?: {
        value: string;
        positive: boolean;
    };
}

export interface RiskDistribution {
    normal: number;
    warning: number;
    critical: number;
}

// ─── Thresholds & Settings ───────────────────────────────────────────────────

export interface ScoreSettingFormValues {
    /** Score ≤ criticalMax → CRITICAL status (default 33) */
    criticalMax: number;
    /** criticalMax < score ≤ warningMax → WARNING status (default 65) */
    warningMax: number;
    actions: {
        onWarning: {
            alert: boolean;
            notify: boolean;
            restrict: boolean;
        };
        onCritical: {
            alert: boolean;
            notify: boolean;
            restrict: boolean;
            block: boolean;
        };
    };
}

// ─── AI Model ─────────────────────────────────────────────────────────────────

export interface ModelMetricItem {
    label: string;
    value: string;
    description: string;
}

export interface AIModel {
    id: string;
    version: string;
    algorithm: string;
    lastRetrain: string;
    nextRetrain: string;
    /** Accuracy 0-100 */
    accuracy: number;
    /** False positive rate 0-100 */
    falsePositiveRate: number;
    trainingEvents: string;
    status: ModelStatus;
}

export interface ModelVersion {
    version: string;
    date: string;
    accuracy: number;
    falsePositiveRate: number;
    trainingEvents: string;
}

export interface RetrainingScheduleForm {
    frequency: "daily" | "weekly" | "monthly";
    /** Hour of day 0-23 */
    hour: number;
    /** Days of historical data to include in training */
    timeWindowDays: number;
    enabled: boolean;
}