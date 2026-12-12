import { expect, test, type Page } from "@playwright/test";
import { createServer, type ServerResponse } from "node:http";
import { readFile, readdir } from "node:fs/promises";
import { resolve } from "node:path";
import { once } from "node:events";

// A real loopback HTTP origin, never a proxy to DEV/TEST.
// Candidates must be built from the same source, with a distinct public offline resource in Q.
const p = resolve(import.meta.dirname, "../../dist/mf-07-login-resume");
const q = resolve(import.meta.dirname, "../../dist/mf07-v5-q");
const user = { id: "a", name: "Titular A", email: "a@example.invalid" };
const account = { id: "caja", name: "Caja privada V3 V5", type: "cash",
  opening_balance: "0.00", opening_date: "2026-01-01", currency: "COP", active: true, revision: 1 };
const category = { id: "salario", name: "Salario", type: "income", active: true, revision: 1 };
const publicPaths = ["/icons/myfinnce-192.png", "/icons/myfinnce-512.png", "/icons/myfinnce-maskable-512.png", "/offline.html"].sort();

test.skip(process.env.MYFINNCE_E2E_PWA_LIFECYCLE !== "1", "Preparar las dos candidatas aisladas V5 y habilitar expresamente la suite.");


async function origin() {
  const state = { revision: "P", failWorker: false, failApi: false, failNavigation: false, signedIn: true, logoutCalls: 0,
    writes: 0, committed: 0, holdWrite: false, loss: "" as "" | "before" | "after",
    keys: [] as string[], movement: null as null | Record<string, unknown>, payload: "", key: "" };
  let release!: () => void;
  const gate = new Promise<void>((r) => { release = r; });
  const staticFiles = new Set(["index.html", "manifest.webmanifest", "service-worker.js", ...publicPaths.map(x => x.slice(1)),
    ...(await readdir(resolve(p, "assets"))).map(x => "assets/" + x),
    ...(await readdir(resolve(q, "assets"))).map(x => "assets/" + x)]);
  const types: Record<string, string> = { html: "text/html", js: "text/javascript", css: "text/css", png: "image/png", webmanifest: "application/manifest+json" };
  function json(res: ServerResponse, status: number, data: unknown) {
    res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store, private" });
    res.end(status === 204 ? undefined : JSON.stringify(data));
  }
  function cutResponse(res: ServerResponse) {
    // Headers and an incomplete body distinguish response loss from a connection
    // failure before headers, which Chromium may retry at transport level.
    res.writeHead(200, { "Content-Type": "application/json", "Content-Length": "1024", "Cache-Control": "no-store, private" });
    res.write("{");
    setTimeout(() => res.destroy(), 40);
  }
  const server = createServer(async (req, res) => {
    try {
      const path = new URL(req.url || "/", "http://127.0.0.1").pathname;
      if (path.startsWith("/api/v1/")) {
        if (state.failApi) return json(res, 503, { error: { code: "unavailable", message: "Prueba sin API" } });
        if (path.endsWith("/auth/csrf/")) return json(res, 200, { csrf_token: "csrf-ficticio" });
        if (path.endsWith("/auth/logout/") && req.method === "POST") {
          state.logoutCalls++; state.signedIn = false; return json(res, 204, null);
        }
        if (!state.signedIn) return json(res, 401, { error: { code: "not_authenticated", message: "Sin sesión" } });
        if (path.endsWith("/users/me/")) return json(res, 200, user);
        if (path.endsWith("/accounts/")) return json(res, 200, { results: [account], next: null });
        if (path.endsWith("/categories/")) return json(res, 200, { results: [category], next: null });
        if (path.endsWith("/dashboard/")) {
          const balance = state.committed ? "1000.00" : "0.00";
          return json(res, 200, { currency: "COP", balance, income: balance, expense: "0.00", net: balance,
            accounts: [{ account_id: account.id, name: account.name, active: true, currency: "COP", balance }],
            by_day: [], expenses_by_category: [], recent: [] });
        }
        if (path.endsWith("/transactions/") && req.method === "POST") {
          const chunks = [];
          for await (const chunk of req) chunks.push(chunk);
          const data = JSON.parse(Buffer.concat(chunks).toString());
          state.writes++;
          const key = String(req.headers["idempotency-key"] ?? "");
          state.keys.push(key);
          if (!/^[a-f0-9-]{36}$/i.test(key)) return json(res, 400, { error: { code: "invalid_key" } });
          if (state.holdWrite) await gate;
          if (state.loss === "before") { state.loss = ""; return cutResponse(res); }
          if (state.key === key && state.movement) {
            if (state.payload !== JSON.stringify(data)) return json(res, 409, { error: { code: "idempotency_conflict" } });
            return json(res, 200, state.movement);
          }
          state.committed++;
          state.key = key; state.payload = JSON.stringify(data);
          state.movement = { ...data, id: "movimiento-v5", account_name: account.name, category_name: category.name };
          if (state.loss === "after") { state.loss = ""; return cutResponse(res); }
          return json(res, 201, state.movement);
        }
        if (path.endsWith("/transactions/")) return json(res, 200, { count: state.committed,
          results: state.movement ? [state.movement] : [], next: null, previous: null });
        return json(res, 404, { error: { code: "not_found", message: "No existe" } });
      }
      if (path === "/service-worker.js" && state.failWorker) { res.writeHead(503); return res.end(); }
      const name = ["/", "/login", "/dashboard", "/cuentas", "/categorias", "/movimientos", "/movimientos/nuevo", "/perfil"].includes(path)
        ? "index.html" : path.slice(1);
      if (state.failNavigation && name === "index.html") return res.destroy();
      if (!staticFiles.has(name)) { res.writeHead(404); return res.end(); }
      const root = state.revision === "Q" ? q : p;
      const data = await readFile(resolve(root, name)).catch(() => readFile(resolve(p, name)));
      res.writeHead(200, { "Content-Type": types[name.split(".").at(-1)!] || "application/octet-stream",
        "Cache-Control": name === "service-worker.js" ? "no-cache" : "public, max-age=0" });
      res.end(data);
    } catch { if (!res.headersSent) res.writeHead(500); res.end(); }
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const addr = server.address();
  if (!addr || typeof addr === "string") throw Error("Origen de prueba inválido");
  return { url: "http://127.0.0.1:" + addr.port, state, release,
    close: async () => { release(); server.closeAllConnections(); await new Promise<void>(r => server.close(() => r())); } };
}

async function controlled(page: Page) {
  await expect(page.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
}
async function cacheInventory(page: Page) {
  return page.evaluate(async () => {
    const names = await caches.keys();
    const own = names.filter(x => x.startsWith("myfinnce-public"));
    const entries = [];
    for (const name of own) {
      const cache = await caches.open(name);
      for (const request of await cache.keys()) {
        const response = await cache.match(request);
        entries.push({ path: new URL(request.url).pathname, type: response?.headers.get("Content-Type"),
          publicQ: new URL(request.url).pathname === "/offline.html" && (await response?.text())?.includes("Revision de prueba Q - V5") });
      }
    }
    return entries.sort((a,b) => a.path.localeCompare(b.path));
  });
}
async function checkCache(page: Page, revisionQ: boolean) {
  await expect.poll(async () => (await cacheInventory(page)).map(x => x.path).sort()).toEqual(publicPaths);
  const items = await cacheInventory(page);
  expect(items.find(x => x.path === "/offline.html")?.publicQ).toBe(revisionQ);
  expect(items.every(x => x.type?.startsWith(x.path.endsWith(".png") ? "image/png" : "text/html"))).toBe(true);
}

test("V3 API inaccesible y cierre offline bloquean dos ventanas", async ({ page, context }) => {
  const env = await origin();
  try {
    await page.goto(env.url + "/dashboard"); await controlled(page);
    const other = await context.newPage();
    await other.goto(env.url + "/dashboard"); await controlled(other);
    await checkCache(other, false);
    env.state.failApi = true;
    await other.getByRole("link", { name: "Historial", exact: true }).click();
    await expect(other.getByRole("heading", { name: "Conexión requerida" })).toBeVisible();
    await expect(other.locator("[data-private]")).toHaveCount(0);
    env.state.failApi = false;
    await other.getByRole("button", { name: "Reintentar" }).click();
    await expect(other.getByRole("heading", { name: "Historial de movimientos" })).toBeVisible();
    await context.setOffline(true);
    for (const tab of [page, other]) {
      await expect(tab.getByRole("heading", { name: "Conexión requerida" })).toBeVisible();
      await expect(tab.locator("[data-private]")).toHaveCount(0);
    }
    await other.getByRole("button", { name: "Cerrar sesión" }).click();
    await expect(other.getByText("Completa el cierre de sesión cuando recuperes la conexión.")).toBeVisible();
    expect(env.state.logoutCalls).toBe(0);
    await context.setOffline(false);
    for (const tab of [page, other]) {
      await tab.bringToFront();
      await expect(tab.getByRole("heading", { name: "Inicia sesión" })).toBeVisible();
      await expect(tab.locator("[data-private]")).toHaveCount(0);
    }
    expect(env.state.logoutCalls).toBeGreaterThan(0);
    expect(env.state.writes).toBe(0);
    await checkCache(other, false);
  } finally { await env.close(); }
});

test("V5 espera escritura, permite aplazar y activa Q sin duplicados", async ({ page, context }) => {
  const env = await origin();
  try {
    await page.goto(env.url + "/dashboard"); await controlled(page);
    const other = await context.newPage();
    await other.goto(env.url + "/dashboard"); await controlled(other);
    await checkCache(other, false);
    await other.evaluate(async () => { const cache = await caches.open("ajena-v5"); await cache.put("/sentinel", new Response("ajena")); });
    env.state.failWorker = true;
    const failed = await other.evaluate(async () => {
      try { await (await navigator.serviceWorker.getRegistration())!.update(); return false; } catch { return true; }
    });
    expect(failed).toBe(true);
    await expect(other.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
    await checkCache(other, false);
    env.state.failWorker = false;
    await page.bringToFront();
    await page.getByRole("link", { name: /Nuevo movimiento/ }).click();
    await expect(page.getByRole("heading", { name: "Nuevo movimiento" })).toBeVisible();
    await page.getByRole("combobox", { name: "Cuenta" }).selectOption(account.id);
    await page.getByRole("combobox", { name: "Categoría" }).selectOption(category.id);
    await page.getByLabel("Importe en COP").fill("1000");
    await page.getByLabel("Descripción").fill("Movimiento ficticio V5");
    env.state.holdWrite = true;
    await page.getByRole("button", { name: "Registrar movimiento" }).click();
    await expect.poll(() => env.state.writes).toBe(1);
    expect(env.state.committed).toBe(0);
    env.state.revision = "Q";
    await other.bringToFront();
    await other.evaluate(async () => { await (await navigator.serviceWorker.getRegistration())!.update(); });
    await expect(other.getByRole("button", { name: "Actualizar", exact: true })).toBeVisible();
    await expect.poll(() => other.evaluate(async () => Boolean((await navigator.serviceWorker.getRegistration())?.waiting))).toBe(true);
    await other.getByRole("button", { name: "Actualizar", exact: true }).click();
    await expect(other.getByText(/Cierra las operaciones abiertas antes de actualizar/)).toBeVisible();
    expect(env.state.committed).toBe(0);
    await expect.poll(() => other.evaluate(async () => Boolean((await navigator.serviceWorker.getRegistration())?.waiting))).toBe(true);
    await other.getByRole("button", { name: "Más tarde" }).click();
    await expect(other.getByRole("button", { name: "Actualizar", exact: true })).toHaveCount(0);
    env.release();
    await expect.poll(() => env.state.committed).toBe(1);
    await page.bringToFront();
    await expect(page.getByText("Movimiento registrado.")).toBeVisible();
    await other.bringToFront();
    await other.reload();
    await controlled(other);
    await expect(other.getByRole("button", { name: "Actualizar", exact: true })).toBeVisible();
    const reloaded = other.waitForEvent("framenavigated", { predicate: frame => frame === other.mainFrame() });
    await other.getByRole("button", { name: "Actualizar", exact: true }).click();
    await reloaded;
    await controlled(other);
    await expect.poll(() => other.evaluate(async () => Boolean((await navigator.serviceWorker.getRegistration())?.waiting))).toBe(false);
    await checkCache(other, true);
    expect(await other.evaluate(async () => (await caches.keys()).includes("ajena-v5"))).toBe(true);
    await other.getByRole("link", { name: "Historial", exact: true }).click();
    await expect(other.getByText("1 movimiento", { exact: true })).toBeVisible();
    await expect(other.getByText("Movimiento ficticio V5", { exact: true })).toBeVisible();
    expect(env.state.writes).toBe(1);
    await context.setOffline(true);
    await other.reload();
    await expect(other.getByText("Revision de prueba Q - V5")).toBeVisible();
    await expect(other.locator("[data-private]")).toHaveCount(0);
    await context.setOffline(false);
    await other.getByRole("link", { name: "Reintentar" }).click();
    await controlled(other);
    expect(env.state.writes).toBe(1);
  } finally { await env.close(); }
});


test("V3 PWA conecta por HTTP real, revoca sesión y excluye datos privados", async ({ page }) => {
  const env = await origin();
  try {
    await page.goto(env.url + "/dashboard");
    await controlled(page);
    await checkCache(page, false);
    await expect(page.locator('select[name="account_id"] option[value="caja"]')).toHaveText(account.name);
    env.state.signedIn = false;
    await page.evaluate(() => {
      Object.defineProperty(document, "hidden", { configurable: true, value: true });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await expect(page.locator("[data-private]")).toBeHidden();
    await page.evaluate(() => {
      Object.defineProperty(document, "hidden", { configurable: true, value: false });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await expect(page.getByRole("heading", { name: "Inicia sesión" })).toBeVisible();
    await expect(page.locator("[data-private]")).toHaveCount(0);
    await checkCache(page, false);
    expect(await page.evaluate(async () => {
      const marker = "Caja privada V3 V5";
      for (const storage of [localStorage, sessionStorage]) {
        if (JSON.stringify(Object.entries(storage)).includes(marker)) return false;
      }
      for (const name of await caches.keys()) {
        const cache = await caches.open(name);
        for (const request of await cache.keys()) {
          if (new URL(request.url).pathname.startsWith("/api/")) return false;
          const response = await cache.match(request);
          if (response?.headers.get("Content-Type")?.includes("text") && (await response.text()).includes(marker)) return false;
        }
      }
      return true;
    })).toBe(true);
  } finally { await env.close(); }
});

for (const loss of ["before", "after"] as const) {
  test("V3 concilia respuesta perdida " + loss + " sin reenvío automático", async ({ page }) => {
    const env = await origin();
    async function fillMovement() {
      await expect(page.getByRole("heading", { name: "Nuevo movimiento" })).toBeVisible();
      await page.getByRole("combobox", { name: "Cuenta" }).selectOption(account.id);
      await page.getByRole("combobox", { name: "Categoría" }).selectOption(category.id);
      await page.getByLabel("Importe en COP").fill("1000");
      await page.getByLabel("Descripción").fill("Movimiento ficticio conciliación");
    }
    try {
      await page.goto(env.url + "/movimientos/nuevo");
      await fillMovement();
      await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
      env.state.loss = loss;
      await page.getByRole("button", { name: "Registrar movimiento" }).click();
      await expect(page.getByRole("heading", { name: "Conexión requerida" })).toBeVisible();
      expect(env.state.writes).toBe(1);
      expect(env.state.committed).toBe(loss === "after" ? 1 : 0);
      await page.getByRole("button", { name: "Reintentar" }).click();
      await expect(page.getByRole("link", { name: "historial", exact: true }).last()).toBeVisible();
      await page.getByRole("navigation", { name: "Navegación principal" }).getByRole("link", { name: "Historial" }).click();
      await expect(page.getByRole("heading", { name: "Verifica el último registro" })).toBeVisible();
      await expect(page.getByText(loss === "after" ? "1 movimiento" : "0 movimientos", { exact: true })).toBeVisible();
      expect(env.state.writes).toBe(1);
      await page.getByRole("link", { name: "Reintentar con la misma clave" }).click();
      await fillMovement();
      await page.getByRole("checkbox").check();
      await page.getByRole("button", { name: "Reintentar registro" }).click();
      await expect(page.getByText("Movimiento registrado.")).toBeVisible();
      await expect(page.getByText("1 movimiento", { exact: true })).toBeVisible();
      expect(env.state.writes).toBe(2);
      expect(env.state.committed).toBe(1);
      expect(env.state.keys[0]).toBe(env.state.keys[1]);
      await checkCache(page, false);
    } finally { await env.close(); }
  });
}

test("V5 activa naturalmente Q al cerrar todas las ventanas", async ({ page, context }) => {
  const env = await origin();
  try {
    await page.goto(env.url + "/dashboard");
    await controlled(page);
    const other = await context.newPage();
    await other.goto(env.url + "/dashboard");
    await controlled(other);
    env.state.revision = "Q";
    await other.evaluate(async () => { await (await navigator.serviceWorker.getRegistration())!.update(); });
    await expect.poll(() => other.evaluate(async () => Boolean((await navigator.serviceWorker.getRegistration())?.waiting))).toBe(true);
    await page.close();
    await other.close();
    const reopened = await context.newPage();
    await reopened.goto(env.url + "/dashboard");
    await controlled(reopened);
    await expect.poll(async () => {
      try { return (await cacheInventory(reopened)).find(x => x.path === "/offline.html")?.publicQ; }
      catch { return false; }
    }).toBe(true);
    await checkCache(reopened, true);
    expect(env.state.writes).toBe(0);
  } finally { await env.close(); }
});


test("V5 reserva Q responde si falla la navegación de red real", async ({ page }) => {
  const env = await origin();
  try {
    await page.goto(env.url + "/dashboard");
    await controlled(page);
    env.state.revision = "Q";
    await page.evaluate(async () => { await (await navigator.serviceWorker.getRegistration())!.update(); });
    await expect(page.getByRole("button", { name: "Actualizar", exact: true })).toBeVisible();
    const reloaded = page.waitForEvent("framenavigated", { predicate: frame => frame === page.mainFrame() });
    await page.getByRole("button", { name: "Actualizar", exact: true }).click();
    await reloaded;
    await controlled(page);
    await checkCache(page, true);
    env.state.failNavigation = true;
    await page.reload();
    await expect(page.getByText("Revision de prueba Q - V5")).toBeVisible();
    await expect(page.locator("[data-private]")).toHaveCount(0);
    env.state.failNavigation = false;
    await page.getByRole("link", { name: "Reintentar" }).click();
    await controlled(page);
    expect(env.state.writes).toBe(0);
  } finally { await env.close(); }
});


test("V4 navegación responsive a 320, 768 y 1280 px CSS", async ({ page, browserName }) => {
  test.skip(browserName !== "chromium", "Métrica de ancho CSS de escritorio; no sustituye equipos físicos.");
  const env = await origin();
  try {
    await page.goto(env.url + "/dashboard");
    await controlled(page);
    for (const width of [320, 768, 1280]) {
      await page.setViewportSize({ width, height: 800 });
      for (const [link, heading] of [
        ["Resumen", "Resumen financiero"], ["Historial", "Historial de movimientos"],
        ["Cuentas", "Cuentas"], ["Categorías", "Categorías"], ["Perfil", "Perfil"]
      ]) {
        await page.getByRole("navigation", { name: "Navegación principal" }).getByRole("link", { name: link, exact: true }).click();
        await expect(page.getByRole("heading", { name: heading, exact: true })).toBeVisible();
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      }
      await page.getByRole("navigation", { name: "Navegación principal" }).getByRole("link", { name: "Historial", exact: true }).click();
      await page.getByRole("link", { name: /Nuevo movimiento/ }).click();
      await expect(page.getByRole("heading", { name: "Nuevo movimiento" })).toBeVisible();
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await expect(page.getByRole("combobox", { name: "Cuenta" })).toBeVisible();
      await expect(page.getByLabel("Importe en COP")).toBeVisible();
    }
    expect(env.state.writes).toBe(0);
  } finally { await env.close(); }
});
