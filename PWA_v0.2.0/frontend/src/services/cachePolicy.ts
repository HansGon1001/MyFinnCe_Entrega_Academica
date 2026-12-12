export const OFFLINE_PAGE = "/offline.html";
const types = new Map([
  [OFFLINE_PAGE, "text/html"],
  ["/icons/myfinnce-192.png", "image/png"],
  ["/icons/myfinnce-512.png", "image/png"],
  ["/icons/myfinnce-maskable-512.png", "image/png"],
]);
const appRoutes = new Set(["/", "/login", "/dashboard", "/cuentas", "/categorias", "/movimientos", "/movimientos/nuevo", "/perfil"]);

export function publicType(url: URL, origin: string) {
  if (url.origin !== origin || url.search || url.hash) return undefined;
  return types.get(url.pathname);
}

export function isAppNavigation(request: Request, origin: string) {
  const url = new URL(request.url);
  return request.method === "GET" && request.mode === "navigate" && url.origin === origin &&
    !url.search && appRoutes.has(url.pathname);
}

export function mayPrecache(response: Response, origin: string) {
  const expected = response.url && publicType(new URL(response.url), origin);
  const actual = response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
  return Boolean(expected && actual === expected && response.status === 200 && !response.redirected &&
    !/\bprivate\b|\bno-store\b/i.test(response.headers.get("Cache-Control") || "") &&
    !/\bcookie\b|\bauthorization\b|\*/i.test(response.headers.get("Vary") || ""));
}
