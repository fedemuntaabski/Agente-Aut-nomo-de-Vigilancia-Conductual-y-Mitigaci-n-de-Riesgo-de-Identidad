import type { StatusType } from "./index";

export interface DashboardSummaryMetric {
    label: string;
    value: string;
    description?: string;
}

export interface UserRiskItem {
    id: string;
    name: string;
    username: string;
    department: string;
    score: number;
    status: StatusType;
    lastActivity: string;
}

export interface AlertItem {
    id: string;
    user: string;
    date: string;
    event: string;
    severity: "Baja" | "Media" | "Alta" | "Crítica";
    status: "Nueva" | "Investigando" | "Resuelta";
}

export interface ModelMetricItem {
    label: string;
    value: string;
    description: string;
}

export interface ScoreSettingFormValues {
    alertThreshold: number;
    criticalThreshold: number;
    lowScoreActions: {
        alert: boolean;
        block: boolean;
        mfa: boolean;
    };
}

export interface UserDetailRecord {
    id: string;
    name: string;
    username: string;
    role: string;
    primaryDevice: string;
    lastConnection: string;
    department: string;
    score: number;
    status: StatusType;
    history: { label: string; value: number }[];
    recentEvents: {
        date: string;
        event: string;
        impact: string;
    }[];
    scoreExplanation: string[];
}