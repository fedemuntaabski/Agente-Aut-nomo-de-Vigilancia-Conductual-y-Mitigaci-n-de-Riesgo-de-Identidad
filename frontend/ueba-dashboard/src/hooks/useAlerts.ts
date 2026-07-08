import { useQuery } from "@tanstack/react-query";
import { fetchAlerts, fetchAlertsByUser } from "../mocks/alerts.mock";

/** All alerts — used by the Alerts Center page */
export function useAlerts() {
    return useQuery({
        queryKey: ["alerts"],
        queryFn: fetchAlerts,
        staleTime: 15_000,
    });
}

/** Alerts scoped to a single user — used by UserDetail page */
export function useUserAlerts(userId: string | undefined) {
    return useQuery({
        queryKey: ["alerts", "user", userId],
        queryFn: () => fetchAlertsByUser(userId!),
        enabled: !!userId,
        staleTime: 15_000,
    });
}
