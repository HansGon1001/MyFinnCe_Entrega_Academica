import { useEffect, useState, type DependencyList } from "react";
import { useSession } from "./session.tsx";

type Resource<T> = { state: "loading" } | { state: "error"; error: unknown } | { state: "loaded"; data: T };

export function useResource<T>(load: (signal: AbortSignal) => Promise<T>, dependencies: DependencyList = [], keepData = false) {
  const { handleError, state } = useSession();
  const ready = state.kind === "ready";
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<Resource<T>>({ state: "loading" });
  useEffect(() => {
    // Cancel previous requests when covered; fetch again after validation.
    if (!ready) return;
    const controller = new AbortController();
    setResult((previous) => keepData && previous.state === "loaded" ? previous : { state: "loading" });
    load(controller.signal).then((data) => {
      if (!controller.signal.aborted) setResult({ state: "loaded", data });
    }).catch((error) => {
      if (!controller.signal.aborted) {
        handleError(error);
        setResult({ state: "error", error });
      }
    });
    return () => controller.abort();
  }, [handleError, ready, revision, keepData, ...dependencies]);
  return { result, reload: () => setRevision((value) => value + 1) };
}
