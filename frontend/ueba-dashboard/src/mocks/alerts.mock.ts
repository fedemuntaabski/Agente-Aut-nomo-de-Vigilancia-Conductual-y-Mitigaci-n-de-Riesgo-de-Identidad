/**
 * Async mock fetchers for alerts.
 */

import { ALERT_ITEMS } from "../data/uebaMock";
import type { AlertItem } from "../types/ueba";

const delay = (ms: number) => new Promise((res) => setTimeout(res, ms));

/** Fetch all alert items */
export async function fetchAlerts(): Promise<AlertItem[]> {
    await delay(550);
    return [...ALERT_ITEMS];
}

/** Fetch alerts for a specific user */
export async function fetchAlertsByUser(userId: string): Promise<AlertItem[]> {
    await delay(400);
    return ALERT_ITEMS.filter((a) => a.userId === userId);
}
