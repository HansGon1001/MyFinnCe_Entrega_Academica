const lockName = "myfinnce-write";

export async function lockWrite<T>(operation: () => Promise<T>): Promise<T> {
  if (!navigator.locks) return operation();
  return await navigator.locks.request(lockName, { mode: "shared" }, async () => await operation());
}

export function holdUncertainWrite() {
  if (!navigator.locks) return () => {};
  const controller = new AbortController();
  let release: () => void;
  const held = new Promise<void>((resolve) => { release = resolve; });
  void navigator.locks.request(lockName, { mode: "shared", signal: controller.signal }, () => held).catch(() => {});
  return () => { release(); controller.abort(); };
}

export function watchWorker(onWaiting: (worker: ServiceWorker | null) => void) {
  if (!import.meta.env.PROD || import.meta.env.MODE === "web" || !("serviceWorker" in navigator)) return;
  let stopped = false;
  let registration: ServiceWorkerRegistration | undefined;
  let controlled = Boolean(navigator.serviceWorker.controller);
  const updateFound = () => {
    const worker = registration?.installing;
    worker?.addEventListener("statechange", () => {
      if (!stopped && worker.state === "installed" && controlled) onWaiting(registration?.waiting ?? worker);
    });
  };
  const check = () => {
    if (!document.hidden && registration) void registration.update().catch(() => {});
  };
  const changed = () => {
    if (controlled) window.location.reload();
    controlled = true;
  };
  navigator.serviceWorker.addEventListener("controllerchange", changed);
  document.addEventListener("visibilitychange", check);
  void navigator.serviceWorker.register("/service-worker.js").then((result) => {
    if (stopped) return;
    registration = result;
    if (controlled && result.waiting) onWaiting(result.waiting);
    if (result.installing) updateFound();
    result.addEventListener("updatefound", updateFound);
    check();
  }).catch(() => {});
  return () => {
    stopped = true;
    registration?.removeEventListener("updatefound", updateFound);
    document.removeEventListener("visibilitychange", check);
    navigator.serviceWorker.removeEventListener("controllerchange", changed);
  };
}

export async function applyWorker(worker: ServiceWorker) {
  if (!navigator.locks) return false;
  return navigator.locks.request(lockName, { ifAvailable: true }, async (lock) => {
    if (!lock) return false;
    const acknowledged = new Promise<boolean>((resolve) => {
      const onChange = () => { clearTimeout(timer); resolve(true); };
      const timer = window.setTimeout(() => {
        navigator.serviceWorker.removeEventListener("controllerchange", onChange);
        resolve(false);
      }, 8000);
      navigator.serviceWorker.addEventListener("controllerchange", onChange, { once: true });
    });
    worker.postMessage("ACTIVATE_MyFinnCe");
    return acknowledged;
  });
}
