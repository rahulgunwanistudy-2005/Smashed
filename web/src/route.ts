import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
window.addEventListener("popstate", () => listeners.forEach((tell) => tell()));

export function go(path: string) {
  window.history.pushState(null, "", path);
  window.scrollTo(0, 0);
  listeners.forEach((tell) => tell());
}

export function usePath() {
  return useSyncExternalStore(
    (tell) => {
      listeners.add(tell);
      return () => listeners.delete(tell);
    },
    () => window.location.pathname,
  );
}
