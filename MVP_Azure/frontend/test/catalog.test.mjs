import { test } from "node:test";
import assert from "node:assert/strict";
import { matchesSearch, quickPeriod, categoryPath } from "../src/services/catalog.ts";
import { createGuest } from "../src/services/guest.ts";
import { today } from "../src/services/money.ts";

test("AC04 búsqueda por caja, acentos, parcial y ruta", () => {
  for (const term of ["COMBUSTIBLE","combustible","transporte combustible","COMBUS"]) assert.ok(matchesSearch("Transporte > Combustible",term));
  assert.ok(matchesSearch("Educación","educacion"));
  assert.ok(matchesSearch("Tecnología","TECNOLOGÍA"));
  assert.ok(!matchesSearch("Transporte","educacion"));
});
test("AC04 rangos civiles inclusivos", () => {
  assert.deepEqual(quickPeriod("week","2026-12-10"),{from:"2026-12-07",to:"2026-12-10"});
  assert.deepEqual(quickPeriod("previous","2024-03-01"),{from:"2024-02-01",to:"2024-02-29"});
  assert.deepEqual(quickPeriod("year","2026-01-01"),{from:"2026-01-01",to:"2026-01-01"});
});
test("AC04 invitado: catálogo, jerarquía, aislamiento, saldo y ocultación", async () => {
  const g=createGuest(), api=g.dataApi, sig=new AbortController().signal;
  const all=await api.categories(sig);
  assert.equal(all.length,99);
  assert.equal(all.filter(c=>!c.parent_id).length,19);
  const root=all.find(c=>c.template_code==="E04"), fuel=all.find(c=>c.template_code==="E04.01");
  assert.equal(categoryPath(fuel,all),"Transporte > Combustible");
  const custom=await api.createCategory({name:"Campus",type:"expense",parent_id:root.id});
  assert.equal(custom.parent_id,root.id);
  await assert.rejects(api.createCategory({name:"COMBUSTIBLE",type:"expense",parent_id:root.id}));
  await assert.rejects(api.createCategory({name:"Tercer nivel",type:"expense",parent_id:fuel.id}));
  await assert.rejects(api.updateCatalog("categories",root.id,1,{name:"Otro"}));
  const account=await api.createAccount({name:"Caja",type:"cash",currency:"COP",opening_balance:"0.00",opening_date:today()});
  const salary=all.find(c=>c.template_code==="I01.01");
  const data={account_id:account.id,category_id:salary.id,type:"income",currency:"COP",amount:"100000.00",effective_date:today(),description:"Prueba"};
  await api.createMovement(data,"income");
  await api.createMovement({...data,category_id:fuel.id,type:"expense",amount:"20000.00"},"expense1");
  await api.createMovement({...data,category_id:root.id,type:"expense",amount:"5000.00"},"expense2");
  const panel=await api.dashboard({},sig);
  assert.equal(panel.balance,"75000.00");
  const group=panel.category_totals_by_root.find(c=>c.category_id===root.id);
  assert.equal(group.amount,"25000.00");assert.equal(group.direct_amount,"5000.00");
  assert.equal((await api.movements({category_id:root.id,category_scope:"subtree"},"1",sig)).count,2);
  assert.equal((await api.movements({category_id:root.id},"1",sig)).count,1);
  await api.updateCatalog("categories",root.id,1,{active:false});
  assert.equal((await api.categories(sig)).find(c=>c.id===fuel.id).effective_active,false);
  await assert.rejects(api.createMovement({...data,category_id:fuel.id,type:"expense",amount:"1.00"},"new"));
  await api.updateCatalog("categories",root.id,2,{active:true});
  assert.equal((await api.categories(sig)).find(c=>c.id===fuel.id).effective_active,true);
  assert.equal((await createGuest().dataApi.categories(sig)).length,99);
  g.dispose();await assert.rejects(api.categories(sig));
});
