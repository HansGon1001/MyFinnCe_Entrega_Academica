import type { Account, Balance, Category, Dashboard, Movement, MovementFilters, MovementInput, Page, User, MovementTemplate, TemplateInput, TemplateChange } from "../types.ts";

const root = "/api/v1/";
type ErrorPayload = { code: string; message: string; fields: Record<string, string[]>; request_id: string };
type ReadOptions = { signal?: AbortSignal; activity?: boolean };

export class ApiError extends Error {
  status: number;
  detail?: ErrorPayload;

  constructor(status: number, detail?: ErrorPayload) {
    super((status === 429 ? "Se alcanzó el límite de solicitudes. Espera unos minutos antes de volver a intentar." : detail?.message) || ({
      401: "Tu sesión terminó. Ingresa de nuevo.",
      403: "No se pudo autorizar la operación.",
      404: "El recurso no está disponible.",
      409: "Los datos cambiaron. Consulta la versión actual.",
      429: "Espera antes de volver a intentar.",
    }[status] ?? "No se pudo completar la solicitud."));
    this.status = status;
    this.detail = detail;
  }
}

export class ConnectionError extends Error {
  constructor() { super("No se pudo establecer una conexión segura con MyFinnCe."); }
}

async function request<T>(path: string, init: RequestInit = {}, activity = false): Promise<T> {
  const url = new URL(path, window.location.origin + root);
  if (url.origin !== window.location.origin || !url.pathname.startsWith(root)) {
    throw new Error("Ruta de API inválida.");
  }
  const timeout = AbortSignal.timeout(12000);
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (activity) headers.set("X-MyFinnCe-Activity", "1");
  let response: Response;
  try {
    response = await fetch(url, { ...init, headers, signal, credentials: "same-origin", cache: "no-store", redirect: "error" });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ConnectionError();
  }
  try {
    if (response.status === 204) return undefined as T;
    const isJson = (response.headers.get("Content-Type") || "").includes("application/json");
    if (!response.ok) {
      if (!isJson && response.status >= 500) throw new ConnectionError();
      const payload = isJson ? await response.json() as { error?: ErrorPayload } : undefined;
      throw new ApiError(response.status, payload?.error);
    }
    if (!isJson) throw new ConnectionError();
    return await response.json() as T;
  } catch (error) {
    if (init.signal?.aborted || error instanceof ApiError) throw error;
    throw new ConnectionError();
  }
}

export function queryString(filters: Record<string, string | undefined>) {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
  return params.size ? "?" + params.toString() : "";
}

function read<T>(path: string, options: ReadOptions = {}) {
  return request<T>(path, { signal: options.signal }, options.activity);
}

async function write<T>(path: string, body: object, method = "POST", key?: string) {
  // The CSRF cookie is HttpOnly. Request the current masked token before each write.
  const token = await read<{ csrf_token: string }>("auth/csrf/");
  const headers = new Headers({ "Content-Type": "application/json", "X-CSRFToken": token.csrf_token });
  if (key) headers.set("Idempotency-Key", key);
  return request<T>(path, { method, body: JSON.stringify(body), headers });
}

async function catalog<T>(path: string, signal: AbortSignal) {
  const results: T[] = [];
  let next: string | null = path + "?active=all&page_size=100";
  while (next) {
    const page: Page<T> = await read<Page<T>>(next, { signal });
    results.push(...page.results);
    next = page.next;
  }
  return results;
}

export const api = {
  user: (options?: ReadOptions) => read<User>("users/me/", options),
  login: (email: string, password: string) => write<User>("auth/login/", { email, password }),
  accessOptions: (signal: AbortSignal) => read<{registration: boolean}>("auth/options/", { signal }),
  register: (name: string, email: string, password: string, confirm_password: string) =>
    write<{created: boolean}>("auth/register/", { name, email, password, confirm_password }),
  logout: () => write<void>("auth/logout/", {}),
  dashboard: (filters: MovementFilters, signal: AbortSignal) => read<Dashboard>("dashboard/" + queryString(filters), { signal }),
  movements: (filters: MovementFilters, page: string, signal: AbortSignal) =>
    read<Page<Movement>>("transactions/" + queryString({ ...filters, page }), { signal }),
  movement: (id: string, signal: AbortSignal) => read<Movement>("transactions/" + encodeURIComponent(id) + "/", { signal }),
  balance: (id: string, signal: AbortSignal) => read<Balance>("accounts/" + encodeURIComponent(id) + "/balance/", { signal }),
  accounts: (signal: AbortSignal) => catalog<Account>("accounts/", signal),
  categories: (signal: AbortSignal) => catalog<Category>("categories/", signal),
  createAccount: (data: Omit<Account, "id" | "active" | "revision">) => write<Account>("accounts/", data),
  createCategory: (data: Pick<Category, "name" | "type" | "parent_id">) => write<Category>("categories/", data),
  updateCatalog: (kind: "accounts" | "categories", id: string, revision: number, change: { name: string } | { active: boolean }) =>
    write<Account | Category>(kind + "/" + encodeURIComponent(id) + "/", { revision, ...change }, "PATCH"),
  movementTemplates: (signal: AbortSignal) => catalog<MovementTemplate>("movement-templates/", signal),
  createTemplate: (data: TemplateInput) => write<MovementTemplate>("movement-templates/", data),
  updateTemplate: (id: string, revision: number, change: TemplateChange) =>
    write<MovementTemplate>("movement-templates/" + encodeURIComponent(id) + "/", { revision, ...change }, "PATCH"),
  createMovement: (data: MovementInput, key: string) => write<Movement>("transactions/", data, "POST", key),
};
