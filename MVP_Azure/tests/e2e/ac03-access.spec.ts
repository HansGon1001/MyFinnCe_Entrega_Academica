import { expect, test, type Page } from "@playwright/test";

async function mockAuth(page: Page, enabled = true) {
  const requests: string[] = [];
  let signedIn = false;
  let registered = false;
  const user = { id: "new-demo-user", name: "Evaluador ficticio", email: "eval@example.invalid" };
  await page.route("**/api/v1/**", async route => {
    const path = new URL(route.request().url()).pathname.slice("/api/v1/".length);
    requests.push(path);
    if (path === "auth/options/") return route.fulfill({json: {registration: enabled}});
    if (path === "auth/csrf/") return route.fulfill({json: {csrf_token: "ficticio"}});
    if (path === "auth/register/" && enabled) {
      expect(route.request().headers()["x-csrftoken"]).toBe("ficticio");
      expect(route.request().postDataJSON()).toEqual({name: user.name, email: user.email, password: "Demo-ficticia-1234!", confirm_password: "Demo-ficticia-1234!"});
      registered = true;
      return route.fulfill({status: 201, json: {created: true}});
    }
    if (path === "auth/login/" && registered) {
      signedIn = true;
      return route.fulfill({json: user});
    }
    if (!signedIn) return route.fulfill({status: 401, json: {error: {code: "not_authenticated", message: "Sin sesión"}}});
    if (path === "users/me/") return route.fulfill({json: user});
    if (path === "accounts/" || path === "categories/") return route.fulfill({json: {results: [], count: 0, next: null, previous: null}});
    if (path === "dashboard/") return route.fulfill({json: {currency: "COP", balance: "0.00", income: "0.00", expense: "0.00", net: "0.00", accounts: [], by_day: [], expenses_by_category: [], recent: []}});
    return route.fulfill({status: 404, json: {error: {code: "not_found", message: "No encontrado"}}});
  });
  return requests;
}

async function nav(page: Page, name: string) {
  await page.getByRole("navigation", {name: "Navegación principal"}).getByRole("link", {name, exact: true}).click();
}

test("AC-03 registro controlado y acceso del nuevo titular", async ({page}) => {
  const requests = await mockAuth(page);
  await page.goto("/login");
  await page.getByRole("button", {name: "Registrarse", exact: true}).click();
  await page.getByLabel("Nombre completo").fill("Evaluador ficticio");
  await page.getByLabel("Correo electrónico").fill("eval@example.invalid");
  await page.getByLabel("Contraseña", {exact: true}).fill("Demo-ficticia-1234!");
  await page.getByLabel("Confirmar contraseña").fill("Demo-ficticia-1234!");
  await page.getByRole("button", {name: "Crear cuenta", exact: true}).click();
  await expect(page.getByText("Cuenta creada. Inicia sesión con tus credenciales.")).toBeVisible();
  await expect(page.getByLabel("Correo electrónico")).toHaveValue("eval@example.invalid");
  await expect(page.getByLabel("Contraseña", {exact: true})).toHaveValue("");
  await page.getByRole("button", {name: "Registrarse", exact:true}).click();
  await expect(page.getByLabel("Nombre completo")).toHaveValue("");
  await expect(page.getByLabel("Contraseña", {exact:true})).toHaveValue("");
  await page.getByRole("button", {name: "Iniciar sesión", exact:true}).click();
  await page.getByLabel("Correo electrónico").fill("eval@example.invalid");
  await page.getByLabel("Contraseña", {exact: true}).fill("Demo-ficticia-1234!");
  await page.getByRole("button", {name: "Ingresar", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Resumen financiero"})).toBeVisible();
  await expect(page.getByText("Hola, Evaluador ficticio. Consulta tus saldos y movimientos.")).toBeVisible();
  expect(requests.filter(path => path === "auth/register/")).toHaveLength(1);
  expect(requests.filter(path => path === "auth/login/")).toHaveLength(1);
});

test("AC-03 invitado crea datos, conserva saldo y elimina al salir", async ({page}) => {
  const requests = await mockAuth(page, false);
  await page.goto("/login");
  await expect(page.getByRole("button", {name: "Registrarse", exact: true})).toHaveCount(0);
  await page.getByRole("button", {name: "Continuar como invitado"}).click();
  await expect(page.getByRole("heading", {name: "Resumen financiero"})).toBeVisible();
  const before = requests.filter(x => !["auth/options/", "users/me/"].includes(x)).length;
  await nav(page, "Cuentas");
  await page.getByRole("button", {name: /Nueva cuenta/i}).click();
  await page.getByLabel("Nombre", {exact:true}).fill("Caja de invitado temporal");
  await page.getByRole("button", {name: "Guardar", exact:true}).click();
  await expect(page.getByText("Caja de invitado temporal", {exact:true})).toBeVisible();
  await nav(page, "Categorías");
  for (const [name, type] of [["Salario demo","income"],["Alimentación demo","expense"]]) {
    await page.getByRole("button", {name: /Nueva categoría/i}).click();
    await page.getByLabel("Nombre", {exact:true}).fill(name);
    await page.locator('form select[name="type"]').selectOption(type);
    await page.getByRole("button", {name:"Guardar", exact:true}).click();
    await expect(page.getByText(name, {exact:true})).toBeVisible();
  }
  for (const [type, category, amount, description] of [["income","Salario demo","100000","Ingreso temporal"],["expense","Alimentación demo","25000","Gasto temporal"]]) {
    await nav(page, "Historial");
    await page.getByRole("link", {name: /Nuevo movimiento/}).click();
    const form = page.getByRole("group", {name:"Datos del movimiento"});
    await form.getByRole("combobox", {name:"Tipo",exact:true}).selectOption(type);
    await form.getByRole("combobox", {name:"Cuenta",exact:true}).selectOption({label:"Caja de invitado temporal"});
    await form.getByRole("combobox", {name:"Categoría",exact:true}).selectOption({label:category});
    await page.getByLabel("Importe en COP").fill(amount);
    await page.getByLabel("Descripción").fill(description);
    await page.getByRole("button", {name:"Registrar movimiento"}).click();
    await expect(page.getByText("Movimiento registrado.")).toBeVisible();
  }
  await nav(page,"Resumen");
  await expect(page.getByRole("heading",{name:"Saldo actual total"})).toBeVisible();
  await expect(page.locator(".metric-primary strong")).toHaveText("COP 75.000");
  expect(requests.filter(x => !["auth/options/", "users/me/"].includes(x)).length).toBe(before);
  expect(await page.evaluate(() => [localStorage, sessionStorage].every(s => !JSON.stringify(Object.entries(s)).includes("Caja de invitado temporal")))).toBe(true);
  await nav(page,"Perfil");
  await page.locator("main").getByRole("button",{name:"Finalizar demostración"}).click();
  await expect(page.getByRole("heading",{name:"Inicia sesión"})).toBeVisible();
  await page.getByRole("button",{name:"Continuar como invitado"}).click();
  await expect(page.locator(".metric-primary strong")).toHaveText("COP 0");
  await page.reload();
  await expect(page.getByRole("heading",{name:"Inicia sesión"})).toBeVisible();
});

test("AC-03 conserva borradores independientes y oculta claves al alternar", async ({page}) => {
  await mockAuth(page);
  await page.goto("/login");
  const email = page.getByLabel("Correo electrónico");
  const password = page.getByLabel("Contraseña", {exact: true});
  await email.fill("login@example.invalid");
  await password.fill("Login-ficticio-123!");
  await page.getByRole("button", {name: "Registrarse", exact: true}).click();
  await expect(email).toHaveValue("");
  await expect(password).toHaveValue("");
  await page.getByLabel("Nombre completo").fill("Evaluador ficticio");
  await email.fill("eval@example.invalid");
  await password.fill("Demo-ficticia-1234!");
  await page.getByLabel("Confirmar contraseña").fill("Demo-ficticia-1234!");
  await page.getByRole("button", {name: "Mostrar contraseña", exact: true}).click();
  await expect(password).toHaveAttribute("type", "text");
  await page.getByRole("button", {name: "Mostrar confirmación"}).click();
  await expect(page.getByLabel("Confirmar contraseña")).toHaveAttribute("type", "text");
  await page.getByRole("button", {name: "Iniciar sesión", exact: true}).click();
  await expect(email).toHaveValue("login@example.invalid");
  await expect(password).toHaveValue("Login-ficticio-123!");
  await expect(password).toHaveAttribute("type", "password");
  await page.getByRole("button", {name: "Registrarse", exact: true}).click();
  await expect(page.getByLabel("Nombre completo")).toHaveValue("Evaluador ficticio");
  await expect(email).toHaveValue("eval@example.invalid");
  await expect(password).toHaveValue("Demo-ficticia-1234!");
  await expect(password).toHaveAttribute("type", "password");
  await expect(page.getByLabel("Confirmar contraseña")).toHaveValue("Demo-ficticia-1234!");
  await expect(page.getByLabel("Confirmar contraseña")).toHaveAttribute("type", "password");
  expect(await page.evaluate(() => [localStorage, sessionStorage].every(s => !/Demo-ficticia|Login-ficticio|eval@example/.test(JSON.stringify(Object.entries(s)))))).toBe(true);
  await page.reload();
  await page.getByRole("button", {name: "Registrarse", exact: true}).click();
  await expect(email).toHaveValue("");
  await expect(password).toHaveValue("");
  await expect(page.getByLabel("Nombre completo")).toHaveValue("");
});

test("AC-03 valida confirmación y explica rechazos sin perder el borrador", async ({page}) => {
  const requests = await mockAuth(page);
  let attempts = 0;
  await page.route("**/api/v1/auth/register/", async route => {
    attempts++;
    const error = attempts === 1
      ? {status: 400, code: "invalid_input", message: "Revisa los datos de la solicitud.", fields: {password: ["password_too_common"]}}
      : attempts === 2
        ? {status: 409, code: "registration_conflict", message: "No se pudo crear la cuenta con esos datos. Si el correo ya está registrado, inicia sesión o usa otro correo.", fields: {}}
        : {status: 429, code: "throttled", message: "Espera antes de volver a intentar.", fields: {}};
    await route.fulfill({status: error.status, json: {error}});
  });
  await page.goto("/login");
  await page.getByRole("button", {name: "Registrarse", exact: true}).click();
  await page.getByLabel("Nombre completo").fill("Evaluador ficticio");
  await page.getByLabel("Correo electrónico").fill("eval@example.invalid");
  await page.getByLabel("Contraseña", {exact:true}).fill("Demo-ficticia-1234!");
  const confirmation = page.getByLabel("Confirmar contraseña");
  await confirmation.fill("Different-fictitious!");
  const submit = page.getByRole("button", {name: "Crear cuenta", exact:true});
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("Las contraseñas no coinciden.");
  expect(attempts).toBe(0);
  expect(requests.filter(x => x === "auth/csrf/")).toHaveLength(0);
  await confirmation.fill("Demo-ficticia-1234!");
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("La contraseña es demasiado común.");
  await expect(page.getByLabel("Correo electrónico")).toHaveValue("eval@example.invalid");
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("Si el correo ya está registrado");
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("Se alcanzó el límite de solicitudes");
  expect(attempts).toBe(3);
});

test("AC-03 descarta borradores al perder la conexión", async ({page}) => {
  await mockAuth(page);
  await page.goto("/login");
  await page.getByRole("button", {name: "Registrarse", exact:true}).click();
  await page.getByLabel("Nombre completo").fill("Evaluador ficticio");
  await page.getByLabel("Correo electrónico").fill("eval@example.invalid");
  await page.getByLabel("Contraseña", {exact:true}).fill("Demo-ficticia-1234!");
  await page.evaluate(() => window.dispatchEvent(new Event("offline")));
  await expect(page.getByRole("heading", {name: "Conexión requerida"})).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await page.getByRole("button", {name: "Registrarse", exact:true}).click();
  await expect(page.getByLabel("Nombre completo")).toHaveValue("");
  await expect(page.getByLabel("Correo electrónico")).toHaveValue("");
  await expect(page.getByLabel("Contraseña", {exact:true})).toHaveValue("");
});
