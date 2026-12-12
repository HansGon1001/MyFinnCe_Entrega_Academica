import { expect, test, type Page } from "@playwright/test";

const user = { id: "a", name: "Titular A", email: "a@example.invalid" };
const account = { id: "caja", name: "Caja ficticia", type: "cash", opening_balance: "0.00", opening_date: "2026-01-01",
  currency: "COP", active: true, revision: 1 };
const categories = [
  { id: "salario", name: "Salario", type: "income", active: true, revision: 1 },
  { id: "alimentacion", name: "Alimentación", type: "expense", active: true, revision: 1 },
];
const demo = {
  currency: "COP", balance: "75000.00", income: "100000.00", expense: "25000.00", net: "75000.00",
  accounts: [{ account_id: account.id, name: account.name, active: true, currency: "COP", balance: "75000.00" }],
  by_day: [{ date: "2026-12-09", income: "100000.00", expense: "25000.00" }],
  expenses_by_category: [{ category_id: "alimentacion", name: "Alimentación", amount: "25000.00" }], recent: [],
};

async function fixture(page: Page, validSession = false) {
  let signedIn = validSession;
  const writes: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname.replace("/api/v1/", "");
    const error = (status: number, code: string) => route.fulfill({ status, json: { error: { code, message: "Error de prueba" } } });
    if (req.method() !== "GET") {
      expect(req.headers()["x-csrftoken"]).toBe("token-de-prueba");
      writes.push(path);
    }
    if (path === "auth/csrf/") return route.fulfill({ json: { csrf_token: "token-de-prueba" } });
    if (path === "auth/login/") {
      signedIn = true;
      return route.fulfill({ json: user });
    }
    if (!signedIn) return error(401, "not_authenticated");
    if (path === "auth/logout/") {
      signedIn = false;
      return route.fulfill({ status: 204 });
    }
    if (path === "users/me/") return route.fulfill({ json: user });
    if (path === "accounts/") return route.fulfill({ json: { results: [account], next: null } });
    if (path === "categories/") return route.fulfill({ json: { results: categories, next: null } });
    if (path === "dashboard/") return route.fulfill({ json: demo });
    if (path === "transactions/") {
      if (req.method() === "POST") {
        expect(req.headers()["idempotency-key"]).toMatch(/^[a-f0-9-]{36}$/);
        expect(req.postDataJSON().amount).toBe("25000.50");
        return route.fulfill({ status: 201, json: { id: "movimiento" } });
      }
      return route.fulfill({ json: { results: [], next: null, previous: null, count: 0 } });
    }
    return error(404, "not_found");
  });
  return writes;
}

test("navegación simulada, teclado, filtros, creación y cierre", async ({ page }) => {
  const writes = await fixture(page);
  await page.goto("/");
  await page.getByLabel("Correo electrónico").fill(user.email);
  await page.getByLabel("Contraseña").fill("ficticia");
  await page.getByLabel("Contraseña").press("Enter");
  await expect(page.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
  await expect(page.getByText("COP 75.000").first()).toBeVisible();
  await page.getByLabel("Desde").fill("2026-12-08");
  const filtered = page.waitForRequest((request) => request.url().includes("dashboard/?from=2026-12-08"));
  await page.getByRole("button", { name: "Aplicar" }).click();
  await filtered;
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.getByRole("link", { name: /Nuevo movimiento/ }).click();
  await expect(page.getByRole("heading", { name: "Nuevo movimiento", exact: true })).toBeVisible();
  const form = page.getByRole("group", { name: "Datos del movimiento" });
  const type = form.getByRole("combobox", { name: "Tipo", exact: true });
  await type.selectOption("expense");
  await expect(type).toHaveValue("expense");
  await form.getByRole("combobox", { name: "Cuenta", exact: true }).selectOption("caja");
  await form.getByRole("combobox", { name: "Categoría", exact: true }).selectOption("alimentacion");
  await page.getByLabel("Importe en COP").fill("25000,50");
  await page.getByLabel("Descripción").fill("Compra ficticia");
  await page.getByRole("button", { name: "Registrar movimiento" }).click();
  await expect(page.getByText("Movimiento registrado.")).toBeVisible();
  await page.getByRole("link", { name: "Perfil" }).click();
  const profile = page.locator("main");
  await expect(profile.getByText(user.email)).toBeVisible();
  await profile.getByRole("button", { name: "Cerrar sesión" }).click();
  await expect(page.getByRole("heading", { name: "Inicia sesión" })).toBeVisible();
  expect(writes).toEqual(["auth/login/", "transactions/", "auth/logout/"]);
});

test("PWA bloquea la vista y recupera por red, sin API en Cache Storage", async ({ page, context }) => {
  await fixture(page, true);
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const cached = await page.evaluate(async () => {
    const keys = await caches.keys();
    const entries = await Promise.all(keys.map(async (key) =>
      (await (await caches.open(key)).keys()).map(({ url }) => new URL(url).pathname)));
    return entries.flat().sort();
  });
  expect(cached).toEqual(["/icons/myfinnce-192.png", "/icons/myfinnce-512.png", "/icons/myfinnce-maskable-512.png", "/offline.html"]);
  await context.setOffline(true);
  await expect(page.getByRole("heading", { name: "Conexión requerida" })).toBeVisible();
  await expect(page.getByText("COP 75.000")).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Sin conexión" })).toBeVisible();
  await context.setOffline(false);
  await page.getByRole("link", { name: "Reintentar" }).click();
  await expect(page.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
});


// Simulate the browser visibility lifecycle deterministically, including headless runs.
async function tabVisibility(page: Page, hidden: boolean) {
  await page.evaluate((value) => {
    Object.defineProperty(document, "hidden", { configurable: true, value });
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
}

async function resumeTab(page: Page) {
  await tabVisibility(page, true);
  await expect(page.locator("[data-private]")).toBeHidden();
  await expect(page.locator("[data-private]")).toHaveCount(1);
  await tabVisibility(page, false);
  await expect(page.locator("[data-private]")).toBeVisible();
}

test("cambio de pestaña conserva filtros y borradores del mismo titular", async ({ page }) => {
  const writes = await fixture(page, true);
  await page.goto("/dashboard");
  await expect(page.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
  await page.locator('select[name="account_id"]').selectOption("caja");
  await page.getByRole("button", { name: "Aplicar" }).click();
  await expect(page.getByRole("heading", { name: "Saldo actual de la cuenta" })).toBeVisible();
  await resumeTab(page);
  await expect(page.locator('select[name="account_id"]')).toHaveValue("caja");
  await expect(page.getByRole("heading", { name: "Saldo actual de la cuenta" })).toBeVisible();
  await page.getByLabel("Desde").fill("2026-12-08");
  await resumeTab(page);
  await expect(page.getByLabel("Desde")).toHaveValue("2026-12-08");
  await page.getByRole("link", { name: "Cuentas", exact: true }).click();
  await page.getByRole("button", { name: /Nueva cuenta/ }).click();
  await page.getByLabel("Nombre", { exact: true }).fill("Borrador cuenta");
  await page.locator('input[name="opening_balance"]').fill("12345");
  await page.locator('select[name="type"]').selectOption("bank");
  await resumeTab(page);
  await expect(page.getByLabel("Nombre", { exact: true })).toHaveValue("Borrador cuenta");
  await expect(page.locator('input[name="opening_balance"]')).toHaveValue("12345");
  await expect(page.locator('select[name="type"]')).toHaveValue("bank");
  await page.getByRole("button", { name: "Cancelar" }).click();
  await page.getByRole("link", { name: "Categorías", exact: true }).click();
  await page.getByRole("button", { name: /Nueva categoría/ }).click();
  await page.getByLabel("Nombre", { exact: true }).fill("Borrador categoria");
  await resumeTab(page);
  await expect(page.getByLabel("Nombre", { exact: true })).toHaveValue("Borrador categoria");
  await page.getByRole("button", { name: "Cancelar" }).click();
  await page.getByRole("link", { name: "Historial", exact: true }).click();
  await page.locator('select[name="account_id"]').selectOption("caja");
  await page.getByRole("button", { name: "Aplicar" }).click();
  await resumeTab(page);
  await expect(page.locator('select[name="account_id"]')).toHaveValue("caja");
  await page.getByRole("link", { name: /Nuevo movimiento/ }).click();
  await page.locator("fieldset select").first().selectOption("expense");
  await page.locator('select[name="account_id"]').selectOption("caja");
  await page.locator('select[name="category_id"]').selectOption("alimentacion");
  await page.getByLabel("Importe en COP").fill("25000,50");
  await page.getByLabel("Descripción").fill("Borrador movimiento");
  await resumeTab(page);
  await expect(page.locator("fieldset select").first()).toHaveValue("expense");
  await expect(page.locator('select[name="account_id"]')).toHaveValue("caja");
  await expect(page.locator('select[name="category_id"]')).toHaveValue("alimentacion");
  await expect(page.getByLabel("Importe en COP")).toHaveValue("25000,50");
  await expect(page.getByLabel("Descripción")).toHaveValue("Borrador movimiento");
  expect(writes).toEqual([]);
});

test("cambio de pestaña exige revalidación y elimina borrador al expirar", async ({ page }) => {
  await fixture(page, true);
  await page.goto("/movimientos/nuevo");
  await page.getByLabel("Descripción").fill("Borrador privado");
  await tabVisibility(page, true);
  await expect(page.locator("[data-private]")).toBeHidden();
  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  let checked = false;
  await page.route("**/api/v1/users/me/", async (route) => {
    checked = true;
    await gate;
    await route.fulfill({ status: 401, json: { error: { code: "not_authenticated", message: "Sesión expirada" } } });
  });
  try {
    await tabVisibility(page, false);
    await expect.poll(() => checked).toBe(true);
    await expect(page.locator("[data-private]")).toBeHidden();
    await expect(page.getByRole("heading", { name: "Verificando conexión" })).toBeVisible();
  } finally {
    release();
  }
  await expect(page.getByRole("heading", { name: "Inicia sesión" })).toBeVisible();
  await expect(page.locator("[data-private]")).toHaveCount(0);
  await expect(page.locator('input[name="description"]')).toHaveCount(0);
});

test("cambio de pestaña no transfiere borradores a otro titular", async ({ page }) => {
  await fixture(page, true);
  await page.goto("/movimientos/nuevo");
  await page.getByLabel("Descripción").fill("Borrador exclusivo A");
  await tabVisibility(page, true);
  await expect(page.locator("[data-private]")).toBeHidden();
  await page.route("**/api/v1/users/me/", (route) => route.fulfill({ json: { id: "b", name: "Titular B", email: "b@example.invalid" } }));
  await page.route("**/api/v1/accounts/?*", (route) => route.fulfill({ json: { results: [], next: null } }));
  await page.route("**/api/v1/categories/?*", (route) => route.fulfill({ json: { results: [], next: null } }));
  await tabVisibility(page, false);
  await expect(page.getByRole("heading", { name: "Nuevo movimiento" })).toBeVisible();
  await expect(page.getByLabel("Descripción")).toHaveValue("");
  await expect(page.locator('select[name="account_id"] option')).toHaveCount(1);
});

test("pérdida de red retira borradores incluso con pestaña oculta", async ({ page, context }) => {
  await fixture(page, true);
  await page.goto("/movimientos/nuevo");
  await page.getByLabel("Descripción").fill("Borrador no persistente");
  await tabVisibility(page, true);
  await expect(page.locator("[data-private]")).toBeHidden();
  await context.setOffline(true);
  await expect(page.locator("[data-private]")).toHaveCount(0);
  await tabVisibility(page, false);
  await expect(page.getByRole("heading", { name: "Conexión requerida" })).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByRole("heading", { name: "Nuevo movimiento" })).toBeVisible();
  await expect(page.getByLabel("Descripción")).toHaveValue("");
});


test("acceso conserva campos durante revalidación de pestaña y los descarta al autenticar", async ({ page }) => {
  const writes = await fixture(page);
  await page.goto("/login");
  const email = page.getByLabel("Correo electrónico");
  const password = page.getByLabel("Contraseña", { exact: true });
  await email.fill(user.email);
  await password.fill("ficticia-solo-prueba");
  await tabVisibility(page, true);
  await expect(email).toBeHidden();
  await expect(password).toHaveCount(1);
  let release!: () => void;
  const gate = new Promise<void>((resolve) => { release = resolve; });
  let checked = false;
  const pattern = "**/api/v1/users/me/";
  const deny = async (route: import("@playwright/test").Route) => {
    checked = true;
    await gate;
    await route.fulfill({ status: 401, json: { error: { code: "not_authenticated", message: "Sin sesión" } } });
  };
  await page.route(pattern, deny);
  try {
    await tabVisibility(page, false);
    await expect.poll(() => checked).toBe(true);
    await expect(email).toBeHidden();
    await expect(page.getByRole("heading", { name: "Verificando conexión" })).toBeVisible();
  } finally {
    release();
  }
  await expect(email).toBeVisible();
  await expect(email).toHaveValue(user.email);
  await expect(password).toHaveValue("ficticia-solo-prueba");
  expect(writes).toEqual([]);
  expect(await page.evaluate(() => {
    const marker = "ficticia-solo-prueba";
    return [localStorage, sessionStorage].some((storage) =>
      Object.keys(storage).some((key) => key.includes(marker) || storage.getItem(key)?.includes(marker)));
  })).toBe(false);
  await page.unroute(pattern, deny);
  await page.getByRole("button", { name: "Ingresar", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
  await expect(password).toHaveCount(0);
  await page.getByRole("link", { name: "Perfil", exact: true }).click();
  await page.locator("main").getByRole("button", { name: "Cerrar sesión" }).click();
  await expect(email).toHaveValue("");
  await expect(password).toHaveValue("");
  expect(writes).toEqual(["auth/login/", "auth/logout/"]);
});

test("acceso descarta credenciales al perder conexión durante suspensión", async ({ page, context }) => {
  const writes = await fixture(page);
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(user.email);
  await page.getByLabel("Contraseña", { exact: true }).fill("ficticia-solo-prueba");
  await tabVisibility(page, true);
  await expect(page.getByLabel("Correo electrónico")).toBeHidden();
  await context.setOffline(true);
  await expect(page.locator('input[name="password"]')).toHaveCount(0);
  await tabVisibility(page, false);
  await expect(page.getByRole("heading", { name: "Conexión requerida" })).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByLabel("Correo electrónico")).toHaveValue("");
  await expect(page.getByLabel("Contraseña", { exact: true })).toHaveValue("");
  expect(writes).toEqual([]);
});

test("acceso descarta credenciales tras señal de cambio de sesión en otra ventana", async ({ page }) => {
  const writes = await fixture(page);
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(user.email);
  await page.getByLabel("Contraseña", { exact: true }).fill("ficticia-solo-prueba");
  await tabVisibility(page, true);
  await page.evaluate(() => {
    const channel = new BroadcastChannel("myfinnce-session");
    channel.postMessage("session");
    channel.close();
  });
  await expect(page.locator('input[name="password"]')).toHaveCount(0);
  await tabVisibility(page, false);
  await expect(page.getByLabel("Correo electrónico")).toHaveValue("");
  await expect(page.getByLabel("Contraseña", { exact: true })).toHaveValue("");
  expect(writes).toEqual([]);
});
