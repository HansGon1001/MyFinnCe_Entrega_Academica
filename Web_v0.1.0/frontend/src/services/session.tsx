import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import type { MovementInput, User } from "../types.ts";
import { api, ApiError, ConnectionError } from "./api.ts";
import { holdUncertainWrite, lockWrite } from "./updates.ts";

type SessionState = { kind: "checking" | "blocked" | "signedOut" | "loginCovered" } | { kind: "ready" | "covered"; user: User };
type Attempt = { owner: string; key: string; release: () => void };
const pendingLogoutKey = "myfinnce-logout-pending";
const SessionContext = createContext<ReturnType<typeof useSessionState> | null>(null);

function pendingLogout() {
  try { return localStorage.getItem(pendingLogoutKey) === "1"; } catch { return false; }
}

function writeLogoutMarker(pending: boolean) {
  try {
    if (pending) localStorage.setItem(pendingLogoutKey, "1");
    else localStorage.removeItem(pendingLogoutKey);
  } catch { /* The active window still retains the pending flag. */ }
}

function useSessionState() {
  const [state, setState] = useState<SessionState>({ kind: "checking" });
  const [logoutPending, setLogoutPending] = useState(pendingLogout);
  const [uncertain, setUncertain] = useState(false);
  const pending = useRef(logoutPending);
  const attempt = useRef<Attempt | null>(null);
  const controller = useRef<AbortController | null>(null);
  const channel = useRef<BroadcastChannel | null>(null);
  const mutation = useRef(false);

  const clearAttempt = useCallback(() => {
    attempt.current?.release();
    attempt.current = null;
    setUncertain(false);
  }, []);

  const block = useCallback(() => {
    controller.current?.abort();
    setState({ kind: "blocked" });
  }, []);

  // Preserve mounted forms in memory only during ordinary visibility changes.
  const suspend = useCallback(() => {
    controller.current?.abort();
    if (!navigator.onLine || pending.current || pendingLogout()) { block(); return; }
    setState((previous) => previous.kind === "ready" || previous.kind === "covered"
      ? { kind: "covered", user: previous.user }
      : previous.kind === "signedOut" ? { kind: "loginCovered" } : previous);
  }, [block]);

  const validate = useCallback(async (cover = true, activity = false) => {
    if (!cover && controller.current) return;
    controller.current?.abort();
    if (!navigator.onLine) { block(); return; }
    const current = new AbortController();
    controller.current = current;
    if (cover) setState((previous) => previous.kind === "ready" || previous.kind === "covered"
      ? { kind: "covered", user: previous.user }
      : previous.kind === "signedOut" || previous.kind === "loginCovered"
        ? { kind: "loginCovered" } : { kind: "checking" });
    try {
      if (pending.current || pendingLogout()) {
        setState({ kind: "checking" });
        await lockWrite(async () => {
          try { await api.logout(); }
          catch (error) { if (!(error instanceof ApiError && error.status === 401)) throw error; }
        });
        if (current.signal.aborted) return;
        pending.current = false;
        writeLogoutMarker(false);
        setLogoutPending(false);
        channel.current?.postMessage("session");
      }
      const user = await api.user({ signal: current.signal, activity });
      if (current.signal.aborted) return;
      if (attempt.current && attempt.current.owner !== user.id) clearAttempt();
      setState({ kind: document.hidden ? "covered" : "ready", user });
    } catch (error) {
      if (current.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401 && !pending.current) {
        clearAttempt();
        setState((previous) => document.hidden && previous.kind === "loginCovered"
          ? previous : { kind: "signedOut" });
      } else {
        setState({ kind: "blocked" });
      }
    } finally {
      if (controller.current === current) controller.current = null;
    }
  }, [block, clearAttempt]);

  const handleError = useCallback((error: unknown) => {
    if (error instanceof ConnectionError || error instanceof ApiError && error.status === 503) {
      block();
    } else if (error instanceof ApiError && error.status === 401) {
      block();
      void validate();
    }
  }, [block, validate]);

  useEffect(() => {
    void validate();
    const recheck = () => { if (!document.hidden) void validate(); };
    const hide = () => { if (document.hidden) flushSync(suspend); else recheck(); };
    const pageHide = () => flushSync(block);
    const onOffline = () => flushSync(block);
    const interval = window.setInterval(() => {
      if (!document.hidden && !mutation.current) void validate(false);
    }, 30000);
    let lastActivity = 0;
    const activity = () => {
      if (!document.hidden && document.querySelector("[data-private]") &&
          !document.querySelector("[data-private]")?.closest("[inert]") &&
          !mutation.current && Date.now() - lastActivity >= 60000) {
        lastActivity = Date.now();
        void validate(false, true);
      }
    };
    if ("BroadcastChannel" in window) {
      channel.current = new BroadcastChannel("myfinnce-session");
      channel.current.onmessage = (event) => {
        if (event.data === "logout") {
          pending.current = true;
          setLogoutPending(true);
          block();
        } else if (event.data === "session") {
          pending.current = pendingLogout();
          setLogoutPending(pending.current);
          // An explicit session change in another tab discards the old tree.
          block();
          recheck();
        }
      };
    }
    const onStorage = (event: StorageEvent) => {
      if (event.key !== pendingLogoutKey) return;
      pending.current = pendingLogout();
      setLogoutPending(pending.current);
      if (pending.current) block(); else recheck();
    };
    window.addEventListener("storage", onStorage);
    window.addEventListener("offline", onOffline);
    window.addEventListener("online", recheck);
    window.addEventListener("pagehide", pageHide);
    window.addEventListener("pageshow", recheck);
    window.addEventListener("keydown", activity);
    window.addEventListener("pointerdown", activity);
    document.addEventListener("visibilitychange", hide);
    return () => {
      controller.current?.abort();
      channel.current?.close();
      window.clearInterval(interval);
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", recheck);
      window.removeEventListener("pagehide", pageHide);
      window.removeEventListener("pageshow", recheck);
      window.removeEventListener("keydown", activity);
      window.removeEventListener("pointerdown", activity);
      document.removeEventListener("visibilitychange", hide);
    };
  }, [block, suspend, validate]);

  async function perform<T>(action: () => Promise<T>) {
    if (mutation.current) throw new Error("Hay una operación en curso.");
    mutation.current = true;
    try { return await lockWrite(action); }
    finally { mutation.current = false; }
  }

  async function login(email: string, password: string) {
    if (!navigator.onLine || document.hidden || state.kind !== "signedOut" || pending.current || pendingLogout()) {
      throw new ConnectionError();
    }
    try {
      await perform(() => api.login(email, password));
      channel.current?.postMessage("session");
      await validate();
    } catch (error) {
      if (error instanceof ConnectionError) block();
      throw error;
    }
  }

  async function logout() {
    pending.current = true;
    writeLogoutMarker(true);
    setLogoutPending(true);
    clearAttempt();
    block();
    channel.current?.postMessage("logout");
    await validate();
  }

  async function save<T>(action: () => Promise<T>) {
    if (!navigator.onLine || document.hidden || state.kind !== "ready" || pending.current) throw new ConnectionError();
    try { return await perform(action); }
    catch (error) { handleError(error); throw error; }
  }

  async function saveMovement(input: MovementInput) {
    if (state.kind !== "ready") throw new ConnectionError();
    const owner = state.user.id;
    await save(async () => {
      const key = attempt.current?.owner === owner ? attempt.current.key : crypto.randomUUID();
      try {
        await api.createMovement(input, key);
        clearAttempt();
      } catch (error) {
        const unknown = error instanceof ConnectionError || error instanceof ApiError && error.status >= 500;
        if (unknown && !attempt.current) {
          attempt.current = { owner, key, release: holdUncertainWrite() };
          setUncertain(true);
        } else if (!unknown && attempt.current && error instanceof ApiError && error.detail?.code === "idempotency_conflict") {
          throw new Error("La clave ya corresponde a un movimiento diferente. Revisa el historial antes de cerrar la verificación.");
        }
        throw error;
      }
    });
  }

  return { state, logoutPending, uncertain, validate, handleError, login, logout, save, saveMovement, clearAttempt };
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const session = useSessionState();
  return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const session = useContext(SessionContext);
  if (!session) throw new Error("SessionProvider requerido");
  return session;
}
