/**
 * Async mock fetchers for users.
 * All functions simulate network latency so TanStack Query hooks behave
 * identically to a real API — swapping the fetcher is the only change needed.
 */

import {
    CANONICAL_USERS,
    TOP_RISK_USERS,
    USER_DETAIL_RECORDS,
} from "../data/uebaMock";
import type { UserDetailRecord, UserRiskItem } from "../types/ueba";

const delay = (ms: number) => new Promise((res) => setTimeout(res, ms));

/** Fetch all monitored users */
export async function fetchUsers(): Promise<UserRiskItem[]> {
    await delay(600);
    return [...CANONICAL_USERS];
}

/** Fetch top-at-risk users (for dashboard widget) */
export async function fetchTopRiskUsers(): Promise<UserRiskItem[]> {
    await delay(400);
    return [...TOP_RISK_USERS];
}

/** Fetch a single user's detail record by ID */
export async function fetchUserDetail(id: string): Promise<UserDetailRecord | null> {
    await delay(700);
    return USER_DETAIL_RECORDS.find((u) => u.id === id) ?? null;
}
