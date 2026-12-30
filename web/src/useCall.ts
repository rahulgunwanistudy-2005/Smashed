import { useEffect, useState } from "react";
import { ApiError, type Call, getCall } from "./api";

type Watched = { call: Call | null; problem: string; lost: boolean };

const WAIT_FOR_CALL_MS = 20_000;

/** Follow a call as it happens. A brand new call may take a moment to exist. */
export function useCall(code: string): Watched {
  const [watched, setWatched] = useState<Watched>({ call: null, problem: "", lost: false });

  useEffect(() => {
    let stopped = false;
    let source: EventSource | null = null;
    let timer = 0;
    const began = Date.now();
    setWatched({ call: null, problem: "", lost: false });

    async function start() {
      try {
        const call = await getCall(code);
        if (stopped) return;
        sessionStorage.removeItem("calling");
        setWatched({ call, problem: "", lost: false });
        if (call.status !== "ended" || (call.channel !== "typed" && !call.recording)) follow();
      } catch (error) {
        if (stopped) return;
        const missing = error instanceof ApiError && error.status === 404;
        if (missing && sessionStorage.getItem("calling") === code && Date.now() - began < WAIT_FOR_CALL_MS) {
          timer = window.setTimeout(start, 1000);
        } else {
          const problem = error instanceof Error ? error.message : "Something went wrong.";
          setWatched({ call: null, problem, lost: false });
        }
      }
    }

    function follow() {
      source = new EventSource(`/api/calls/${code}/live`);
      source.onmessage = (event) => {
        const call = JSON.parse(event.data) as Call;
        setWatched({ call, problem: "", lost: false });
        if (call.status === "ended") {
          source?.close();
          if (call.channel !== "typed" && !call.recording) timer = window.setTimeout(recheck, 4000);
        }
      };
      source.onerror = () => setWatched((now) => ({ ...now, lost: now.call?.status !== "ended" }));
    }

    // The recording arrives a few seconds after the call ends
    let tries = 0;
    async function recheck() {
      const call = await getCall(code).catch(() => null);
      if (stopped || !call) return;
      setWatched({ call, problem: "", lost: false });
      if (!call.recording && ++tries < 8) timer = window.setTimeout(recheck, 4000);
    }

    void start();
    return () => {
      stopped = true;
      source?.close();
      window.clearTimeout(timer);
    };
  }, [code]);

  return watched;
}
