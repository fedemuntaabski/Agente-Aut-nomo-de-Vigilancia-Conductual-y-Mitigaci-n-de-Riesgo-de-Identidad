import { useQuery } from "@tanstack/react-query";
import {
    fetchModel,
    fetchModelVersions,
    fetchRetrainingSchedule,
} from "../mocks/model.mock";

/** Current AI model status */
export function useModel() {
    return useQuery({
        queryKey: ["model"],
        queryFn: fetchModel,
        staleTime: 60_000,
    });
}

/** Historical model versions for the metrics chart */
export function useModelVersions() {
    return useQuery({
        queryKey: ["model", "versions"],
        queryFn: fetchModelVersions,
        staleTime: 60_000,
    });
}

/** Current retraining schedule */
export function useRetrainingSchedule() {
    return useQuery({
        queryKey: ["model", "schedule"],
        queryFn: fetchRetrainingSchedule,
        staleTime: 60_000,
    });
}
