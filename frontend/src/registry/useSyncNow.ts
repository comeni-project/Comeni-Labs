import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { post } from "../api/client";

/** *Sync now*. `queued: false` means one is already running; either way the page re-reads. */
export function useSyncNow() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => post<{ queued: boolean }>("/forge/catalogue/sync", {}),
    onSuccess: () => client.invalidateQueries({ queryKey: ["catalogue"] }),
  });
}

/** Opening the Registry brings it up to date: the server syncs the catalogue if it is a day old
 *  and looks for a newer registry release. Asked once per opening; the server decides what is
 *  due, and the page re-reads so a sync it started shows as *Syncing*. */
export function useRefreshOnOpen() {
  const client = useQueryClient();
  const asked = useRef(false);
  const refresh = useMutation({
    mutationFn: () => post<{ syncing: boolean }>("/forge/catalogue/refresh", {}),
    onSuccess: ({ syncing }) => { if (syncing) void client.invalidateQueries({ queryKey: ["catalogue"] }); },
  });
  const { mutate } = refresh;
  useEffect(() => {
    if (asked.current) return;
    asked.current = true;
    mutate();
  }, [mutate]);
}
