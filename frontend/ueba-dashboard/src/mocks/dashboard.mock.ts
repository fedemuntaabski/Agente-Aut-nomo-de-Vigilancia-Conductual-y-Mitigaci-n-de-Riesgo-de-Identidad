/**
 * Async mock fetchers for dashboard summary data.
 */

import {
    DASHBOARD_METRICS,
    ORG_RISK_HISTORY,
    RISK_DISTRIBUTION,
    TOP_RISK_USERS,
} from "../data/uebaMock";
import type {
    DashboardSummaryMetric,
    RiskDistribution,
    UserRiskItem,
} from "../types/ueba";

const delay = (ms: number) => new Promise((res) => setTimeout(res, ms));

export interface DashboardData {
    metrics: DashboardSummaryMetric[];
    orgRiskHistory: { label: string; value: number }[];
    riskDistribution: RiskDistribution;
    topRiskUsers: UserRiskItem[];
}

export async function fetchDashboard(): Promise<DashboardData> {
    await delay(650);
    return {
        metrics: DASHBOARD_METRICS,
        orgRiskHistory: ORG_RISK_HISTORY,
        riskDistribution: RISK_DISTRIBUTION,
        topRiskUsers: TOP_RISK_USERS,
    };
}
