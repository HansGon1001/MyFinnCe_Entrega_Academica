import { expect, test, type Page } from "@playwright/test";

const authorized = process.env.MYFINNCE_E2E_DEV === "1";

async function login(page: Page, titular: "a" | "b", password: string) {
  await page.goto("/login");
  await page.getByLabel("Correo electrónico").fill(titular + "@example.invalid");
  await page.getByLabel("Contraseña").fill(password);
  await page.getByRole("button", { name: "Ingresar" }).click();
  await expect(page.getByRole("heading", { name: "Resumen financiero" })).toBeVisible();
}

async function logout(page: Page) {
  await page.getByRole("link", { name: "Perfil" }).click();
  await page.locator("main").getByRole("button", { name: "Cerrar sesión" }).click();
  await expect(page.getByRole("heading", { name: "Inicia sesión" })).toBeVisible();
}

test("DEV autorizado conserva COP 75.000 y aísla titulares", async ({ page }, info) => {
  test.skip(!authorized || info.project.name !== "Desktop Chrome", "Requiere DEV autorizado y un solo perfil.");
  test.setTimeout(120000);
  const a = process.env.MYFINNCE_DEMO_A_PASSWORD;
  const b = process.env.MYFINNCE_DEMO_B_PASSWORD;
  if (!a || !b) throw new Error("Inyecta las contraseñas ficticias en el entorno de la prueba.");
  const stamp = Date.now();
  const name = "Caja académica " + stamp;
  await login(page, "a", a);
  await page.getByRole("link", { name: "Cuentas" }).click();
  await page.getByRole("button", { name: "Nueva cuenta" }).click();
  await page.getByLabel("Nombre", { exact: true }).fill(name);
  await page.getByRole("button", { name: "Guardar", exact: true }).click();
  await expect(page.getByText(name, { exact: true })).toBeVisible();
  for (const item of [
    { type: "income", category: "Salario", amount: "100000", description: "Ingreso académico " + stamp },
    { type: "expense", category: "Alimentación", amount: "25000", description: "Gasto académico " + stamp },
  ]) {
    await page.goto("/movimientos/nuevo");
    await page.getByRole("combobox", { name: "Tipo", exact: true }).selectOption(item.type);
    await page.getByRole("combobox", { name: "Cuenta", exact: true }).selectOption({ label: name });
    await page.getByRole("combobox", { name: "Categoría", exact: true }).selectOption({ label: item.category });
    await page.getByLabel("Importe en COP").fill(item.amount);
    await page.getByLabel("Descripción").fill(item.description);
    await page.getByRole("button", { name: "Registrar movimiento" }).click();
    await expect(page.getByText("Movimiento registrado.")).toBeVisible();
  }
  await logout(page);
  await login(page, "a", a);
  const id = await page.getByRole("combobox", { name: "Cuenta", exact: true }).locator("option").filter({ hasText: name }).getAttribute("value");
  expect(id).toBeTruthy();
  await page.getByRole("combobox", { name: "Cuenta", exact: true }).selectOption({ label: name });
  await page.getByRole("button", { name: "Aplicar" }).click();
  await expect(page.getByRole("heading", { name: "Saldo actual de la cuenta" })).toBeVisible();
  await expect(page.getByText("COP 75.000").first()).toBeVisible();
  await page.getByRole("link", { name: "Ver historial" }).click();
  await page.getByRole("combobox", { name: "Cuenta", exact: true }).selectOption({ label: name });
  await page.getByRole("button", { name: "Aplicar" }).click();
  await expect(page.getByRole("button", { name: "Ingreso académico " + stamp })).toBeVisible();
  await expect(page.getByRole("button", { name: "Gasto académico " + stamp })).toBeVisible();
  await expect(page.getByText("2 movimientos")).toBeVisible();
  await logout(page);
  await login(page, "b", b);
  await expect(page.getByRole("combobox", { name: "Cuenta", exact: true }).locator("option").filter({ hasText: name })).toHaveCount(0);
  const response = await page.request.get("/api/v1/transactions/?account_id=" + id);
  expect(response.status()).toBe(404);
  expect((await page.request.get("/api/v1/accounts/" + id + "/balance/")).status()).toBe(404);
});
