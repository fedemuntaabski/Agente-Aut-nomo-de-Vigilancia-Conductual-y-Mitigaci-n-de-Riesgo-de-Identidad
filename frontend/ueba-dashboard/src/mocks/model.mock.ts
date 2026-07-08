/**
 * Async mock fetchers for the AI model panel.
 */

import {
    AI_MODEL,
    MODEL_VERSIONS,
    DEFAULT_RETRAINING_SCHEDULE,
} from "../data/uebaMock";
import type { AIModel, ModelVersion, RetrainingScheduleForm } from "../types/ueba";

const delay = (ms: number) => new Promise((res) => setTimeout(res, ms));

export async function fetchModel(): Promise<AIModel> {
    await delay(500);
    return { ...AI_MODEL };
}

export async function fetchModelVersions(): Promise<ModelVersion[]> {
    await delay(400);
    return [...MODEL_VERSIONS];
}

export async function fetchRetrainingSchedule(): Promise<RetrainingScheduleForm> {
    await delay(300);
    return { ...DEFAULT_RETRAINING_SCHEDULE };
}

/** Simulated retrain trigger — resolves after a short delay */
export async function triggerRetrain(): Promise<{ queued: boolean; message: string }> {
    await delay(1500);
    return { queued: true, message: "Reentrenamiento encolado. Comenzará en los próximos minutos." };
}
