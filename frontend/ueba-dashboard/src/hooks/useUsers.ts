import { useQuery } from "@tanstack/react-query";
import { fetchUsers, fetchTopRiskUsers } from "../mocks/users.mock";

/** All monitored users — used by the Users list page */
export function useUsers() {
    return useQuery({
        queryKey: ["users"],
        queryFn: fetchUsers,
        staleTime: 30_000,
    });
}

/** Top at-risk users — used by the Dashboard widget */
export function useTopRiskUsers() {
    return useQuery({
        queryKey: ["users", "top-risk"],
        queryFn: fetchTopRiskUsers,
        staleTime: 30_000,
    });
}
