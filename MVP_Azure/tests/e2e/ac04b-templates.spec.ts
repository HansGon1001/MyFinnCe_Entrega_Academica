import {expect,test} from "@playwright/test";

test("AC-04B invitado crea, busca, usa y archiva plantillas sin escrituras API",async({page})=>{
  const writes:string[]=[];
  await page.route("**/api/v1/**",async route=>{
    const path=new URL(route.request().url()).pathname;
    if(route.request().method()!=="GET")writes.push(path);
    if(path.endsWith("/auth/options/"))return route.fulfill({json:{registration:true}});
    return route.fulfill({status:401,json:{error:{code:"not_authenticated",message:"Sin sesion"}}});
  });
  await page.goto("/login");
  await page.getByRole("button",{name:"Continuar como invitado"}).click();
  const nav=page.getByRole("navigation",{name:"Navegacion principal".replace("cion","ci\u00f3n")});
  await nav.getByRole("link",{name:"Historial",exact:true}).click();
  await page.getByRole("link",{name:/Nuevo movimiento/}).click();
  await page.getByRole("button",{name:"Mis plantillas",exact:true}).click();
  await page.getByRole("button",{name:"+ Nueva plantilla",exact:true}).click();
  await page.getByLabel("Nombre de plantilla",{exact:true}).fill("Campus");
  await page.getByRole("combobox",{name:"Categoria de plantilla",exact:true}).selectOption({label:"Transporte > Combustible"});
  await page.getByLabel("Descripcion de plantilla",{exact:true}).fill("Viaje universitario");
  await page.getByRole("button",{name:"Guardar plantilla",exact:true}).click();
  await expect(page.getByText("Campus",{exact:true})).toBeVisible();
  await page.getByRole("searchbox",{name:"Buscar plantilla propia"}).fill("CAMPUS");
  await page.getByRole("button",{name:"Usar plantilla",exact:true}).click();
  await expect(page.getByLabel("Descripcion".replace("cion","ci\u00f3n"),{exact:true})).toHaveValue("Viaje universitario");
  await expect(page.getByLabel("Importe en COP")).toHaveValue("");
  await page.getByRole("button",{name:"Mis plantillas",exact:true}).click();
  await page.getByRole("button",{name:"Editar plantilla",exact:true}).click();
  await page.getByLabel("Nombre de plantilla",{exact:true}).fill("Universidad");
  await page.getByRole("button",{name:"Guardar plantilla",exact:true}).click();
  await expect(page.getByText("Universidad",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"Archivar plantilla",exact:true}).click();
  await page.getByRole("button",{name:"Confirmar archivo",exact:true}).click();
  await expect(page.getByRole("button",{name:"Usar plantilla",exact:true})).toBeDisabled();
  expect(writes).toHaveLength(0);
});
