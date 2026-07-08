import { useQuery } from "@tanstack/react-query";
import { fetchUserDetail } from "../mocks/users.mock";

/** Single user detail — used by the UserDetail page */
export function useUserDetail(id: string | undefined) {
    return useQuery({
        queryKey: ["users", id],
        queryFn: () => fetchUserDetail(id!),
        enabled: !!id,
        staleTime: 30_000,
    });
}
