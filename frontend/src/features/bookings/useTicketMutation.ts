import { useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "../../api/client";
import type { Booking } from "../../api/contracts";
export function useTicketMutation<T>(
  mutationFn: (value: T) => Promise<Booking>,
) {
  const client = useQueryClient();
  const submitted = useRef(false);
  const mutation = useMutation({
    mutationFn,
    retry: false,
    networkMode: "always",
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["events"] });
      void client.invalidateQueries({ queryKey: ["bookings"] });
    },
  });
  const error = mutation.error;
  const uncertain =
    error !== null && (!(error instanceof ApiError) || error.status >= 500);
  // A dialog represents one attempt. Two clicks can precede the pending render.
  function mutate(value: T) {
    if (submitted.current) return;
    submitted.current = true;
    mutation.mutate(value);
  }
  return { ...mutation, mutate, uncertain };
}
