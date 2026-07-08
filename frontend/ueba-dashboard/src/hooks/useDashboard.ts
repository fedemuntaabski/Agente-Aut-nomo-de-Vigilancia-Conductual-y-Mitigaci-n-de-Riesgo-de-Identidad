import { useQuery } from "@tanstack/react-query";
import { fetchDashboard } from "../mocks/dashboard.mock";

/** Dashboard summary data — metrics, org history, distribution, top-risk users */
export function useDashboard() {
    return useQuery({
        queryKey: ["dashboard"],
        queryFn: fetchDashboard,
        staleTime: 30_000,
    });
}
