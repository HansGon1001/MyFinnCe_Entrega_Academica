import {test} from "node:test";
import assert from "node:assert/strict";
import {createGuest} from "../src/services/guest.ts";

test("AC04B guest templates CRUD, no financial write, isolation and disposal",async()=>{
  const g=createGuest(), api=g.dataApi, signal=new AbortController().signal;
  const all=await api.categories(signal);
  const root=all.find(c=>c.template_code==="E04");
  const fuel=all.find(c=>c.template_code==="E04.01");
  const input={name:"Campus",type:"expense",category_id:fuel.id,account_id:null,description:"Viaje"};
  const t=await api.createTemplate(input);
  assert.equal(t.available,true);
  assert.equal((await api.movements({},"1",signal)).count,0);
  await assert.rejects(api.createTemplate({...input,name:"CAMPUS"}));
  await assert.rejects(api.createTemplate({...input,name:"Incompatible",type:"income"}));
  await assert.rejects(api.updateTemplate(t.id,2,{name:"Otro"}));
  const edited=await api.updateTemplate(t.id,1,{name:"Universidad"});
  assert.equal(edited.revision,2);
  await api.updateCatalog("categories",root.id,1,{active:false});
  assert.equal((await api.movementTemplates(signal))[0].available,false);
  await api.updateCatalog("categories",root.id,2,{active:true});
  assert.equal((await api.movementTemplates(signal))[0].available,true);
  await api.updateTemplate(t.id,2,{active:false});
  await assert.rejects(api.updateTemplate(t.id,3,{name:"Otro"}));
  assert.equal((await createGuest().dataApi.movementTemplates(signal)).length,0);
  g.dispose();
  await assert.rejects(api.movementTemplates(signal));
});
