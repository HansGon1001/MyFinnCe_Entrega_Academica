import {expect,test} from "@playwright/test";

test("AC-04 invitado busca categorías, usa plantillas y conserva saldo",async({page})=>{
  const writes:string[]=[];
  await page.route("**/api/v1/**",async route=>{
    const path=new URL(route.request().url()).pathname;
    if(route.request().method()!=="GET")writes.push(path);
    if(path.endsWith("/auth/options/"))return route.fulfill({json:{registration:true}});
    return route.fulfill({status:401,json:{error:{code:"not_authenticated",message:"Sin sesión"}}});
  });
  await page.goto("/login");
  await page.getByRole("button",{name:"Continuar como invitado"}).click();
  const nav=page.getByRole("navigation",{name:"Navegación principal"});
  await nav.getByRole("link",{name:"Categorías",exact:true}).click();
  const search=page.getByRole("searchbox",{name:"Buscar categoría o subcategoría"});
  await expect(page.getByRole("button",{name:"Transporte",exact:true})).toBeVisible();
  await search.click();
  await search.pressSequentially("COMBUSTIBLE");
  await expect(search).toHaveValue("COMBUSTIBLE");
  await expect(page.getByText("Combustible",{exact:true})).toBeVisible();
  await expect(page.getByText("Transporte",{exact:true})).toBeVisible();
  await search.fill("educacion");
  await expect(page.getByText("Matrícula",{exact:true})).toBeVisible();
  await search.fill("sin resultado 789");
  await expect(page.getByText("No se encontraron categorías.")).toBeVisible();
  await page.getByRole("button",{name:"Limpiar búsqueda"}).click();
  await nav.getByRole("link",{name:"Cuentas",exact:true}).click();
  await page.getByRole("button",{name:"Añadir Cuenta de ahorros",exact:true}).click();
  await expect(page.getByLabel("Nombre",{exact:true})).toHaveValue("Cuenta de ahorros");
  await page.getByLabel("Saldo de apertura en COP").fill("0");
  await page.getByRole("button",{name:"Guardar",exact:true}).click();
  await expect(page.getByText("Registro creado.")).toBeVisible();
  for(const [template,amount] of [["Salario mensual","100000"],["Compra de combustible","25000"]]){
    await nav.getByRole("link",{name:"Historial",exact:true}).click();
    await page.getByRole("link",{name:/Nuevo movimiento/}).click();
    await page.getByRole("button",{name:template,exact:true}).click();
    await page.getByRole("combobox",{name:"Cuenta",exact:true}).selectOption({label:"Cuenta de ahorros"});
    await page.getByLabel("Importe en COP").fill(amount);
    await page.getByRole("button",{name:"Registrar movimiento",exact:true}).click();
    await expect(page.getByText("Movimiento registrado.")).toBeVisible();
  }
  await nav.getByRole("link",{name:"Resumen",exact:true}).click();
  await expect(page.locator(".metric-primary strong")).toHaveText("COP 75.000");
  await page.getByRole("button",{name:"Hoy",exact:true}).click();
  await expect(page.locator(".metric-primary strong")).toHaveText("COP 75.000");
  await expect(page.getByText("Transporte",{exact:true})).toBeVisible();
  expect(writes).toHaveLength(0);
});
