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
