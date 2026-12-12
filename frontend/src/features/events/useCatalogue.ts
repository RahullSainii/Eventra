import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "../auth/AuthProvider";
import type { EventRecord } from "../../api/contracts";
export function useCatalogue() {
  const { api } = useAuth().session!;
  const [params, setParams] = useSearchParams();
  const search = params.toString();
  const client = useQueryClient();
  const events = useQuery({
    queryKey: ["events", search],
    queryFn: ({ signal }) =>
      api.get<EventRecord[]>(
        search ? `/api/events/search?${search}` : "/api/events",
        signal,
      ),
  });
  const items = events.data ?? [];
  const all = client.getQueryData<EventRecord[]>(["events", ""]) ?? items;
  const categories = [...new Set(all.map((e) => e.category))].sort();
  return { events, items, search, params, setParams, categories };
}
