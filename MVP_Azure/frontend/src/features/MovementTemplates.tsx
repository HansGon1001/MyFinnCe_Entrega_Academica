import { useRef, useState, type FormEvent } from "react";
import { ErrorMessage, Field, Notice, ResourceView, readForm, value } from "../components/ui.tsx";
import { categoryPath, eligible, matchesSearch } from "../services/catalog.ts";
import { useSession } from "../services/session.tsx";
import { useResource } from "../services/useResource.ts";
import type { Account, Category, MovementTemplate, MovementType, TemplateInput } from "../types.ts";

export function MovementTemplates({accounts,categories,onUse}: {
  accounts:Account[]; categories:Category[]; onUse:(t:MovementTemplate)=>void;
}) {
  const session=useSession();
  const resource=useResource(signal=>session.dataApi.movementTemplates(signal));
  const [search,setSearch]=useState("");
  const [filter,setFilter]=useState("all");
  const [action,setAction]=useState<"create"|"edit"|"archive"|null>(null);
  const [target,setTarget]=useState<MovementTemplate>();
  const [kind,setKind]=useState<MovementType>("expense");
  const [categoryId,setCategoryId]=useState("");
  const [categorySearch,setCategorySearch]=useState("");
  const [accountId,setAccountId]=useState("");
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState<unknown>(null);
  const [notice,setNotice]=useState("");
  const busy=useRef(false);
  const categoryLabel=(id:string)=>{const c=categories.find(c=>c.id===id);return c?categoryPath(c,categories):"Categoria no disponible";};
  const accountLabel=(id:string|null)=>id?accounts.find(a=>a.id===id)?.name??"Cuenta no disponible":"Elegir al registrar";
  const available=(t:MovementTemplate)=>t.available&&t.active&&categories.some(c=>c.id===t.category_id&&c.type===t.type&&eligible(c))&&
    (!t.account_id||accounts.some(a=>a.id===t.account_id&&a.active));
  function begin(a:typeof action,t?:MovementTemplate) {
    setAction(a);setTarget(t);setKind(t?.type??"expense");setCategoryId(t?.category_id??"");
    setAccountId(t?.account_id??"");setCategorySearch("");setError(null);setNotice("");
  }
  async function submit(event:FormEvent<HTMLFormElement>) {
    const form=readForm(event);
    if(busy.current||!action)return;
    busy.current=true;setSaving(true);setError(null);
    try {
      if(action==="archive"&&target) {
        await session.save(()=>session.dataApi.updateTemplate(target.id,target.revision,{active:false}));
      } else {
        const input:TemplateInput={name:value(form,"name"),type:kind,category_id:categoryId,
          account_id:accountId||null,description:value(form,"description")};
        if(action==="edit"&&target) await session.save(()=>session.dataApi.updateTemplate(target.id,target.revision,input));
        else await session.save(()=>session.dataApi.createTemplate(input));
      }
      setNotice(action==="archive"?"Plantilla archivada.":"Plantilla guardada. No se ha registrado ningun movimiento.");
      setAction(null);resource.reload();
    } catch(reason){setError(reason);}
    finally{busy.current=false;setSaving(false);}
  }
  return <section className="surface stack" aria-label="Mis plantillas">
    <h2>Mis plantillas de movimientos</h2>
    <p>{session.guest?"Las plantillas del invitado se eliminan al finalizar la demostracion.":"Guarda tus datos frecuentes para reutilizarlos. No se guardan importe ni fecha, ni se realizan pagos automaticos."}</p>
    <div className="form-actions"><button className="btn btn-primary" type="button" onClick={()=>begin("create")} disabled={saving}>+ Nueva plantilla</button></div>
    {notice&&<Notice>{notice}</Notice>}
    {error!==null&&<ErrorMessage error={error}/>}
    {action&&<form key={action+(target?.id??"")} onSubmit={submit}><fieldset className="stack" disabled={saving}>
      <legend>{action==="archive"?"Archivar plantilla":action==="edit"?"Editar plantilla":"Nueva plantilla"}</legend>
      {action==="archive"?<p>Archivar {target?.name}. No se eliminan movimientos ni se puede reactivar la plantilla.</p>:<>
        <Field label="Nombre de plantilla"><input className="form-control" name="name" maxLength={100} required defaultValue={target?.name}/></Field>
        <Field label="Tipo de plantilla"><select className="form-select" value={kind} onChange={e=>{setKind(e.target.value as MovementType);setCategoryId("");setCategorySearch("");}}><option value="income">Ingreso</option><option value="expense">Gasto</option></select></Field>
        <Field label="Buscar categoria de plantilla"><input className="form-control" type="search" value={categorySearch} onChange={e=>setCategorySearch(e.target.value)}/></Field>
        <Field label="Categoria de plantilla"><select className="form-select" required value={categoryId} onChange={e=>setCategoryId(e.target.value)}>
          <option value="">Selecciona una categoria</option>
          {categories.filter(c=>c.type===kind&&eligible(c)&&(c.id===categoryId||matchesSearch(categoryPath(c,categories),categorySearch))).map(c=><option key={c.id} value={c.id}>{categoryPath(c,categories)}</option>)}
        </select></Field>
        <Field label="Cuenta de plantilla (opcional)"><select className="form-select" value={accountId} onChange={e=>setAccountId(e.target.value)}>
          <option value="">Elegir al registrar</option>{accounts.filter(a=>a.active).map(a=><option key={a.id} value={a.id}>{a.name}</option>)}
        </select></Field>
        <Field label="Descripcion de plantilla"><input className="form-control" name="description" maxLength={500} required defaultValue={target?.description}/></Field>
      </>}
      <div className="form-actions"><button className="btn btn-primary">{saving?"Guardando...":action==="archive"?"Confirmar archivo":"Guardar plantilla"}</button>
        <button type="button" className="btn btn-light" onClick={()=>begin(null)}>Cancelar</button></div>
    </fieldset></form>}
    <Field label="Buscar plantilla propia"><input className="form-control" type="search" value={search} onChange={e=>setSearch(e.target.value)}/></Field>
    <Field label="Estado de plantilla"><select className="form-select" value={filter} onChange={e=>setFilter(e.target.value)}>
      <option value="all">Todas</option><option value="available">Disponibles</option><option value="unavailable">No disponibles</option><option value="archived">Archivadas</option>
    </select></Field>
    <ResourceView resource={resource}>{items=>{
      const found=items.filter(t=>(filter==="all"||filter==="available"&&available(t)||filter==="unavailable"&&t.active&&!available(t)||filter==="archived"&&!t.active)&&
        matchesSearch(t.name+" "+t.description+" "+categoryLabel(t.category_id),search));
      return found.length?<ul className="record-list">{found.map(t=><li className="catalog-row" key={t.id}><div className="record-details">
        <strong>{t.name}</strong><span>{categoryLabel(t.category_id)} ? {accountLabel(t.account_id)}</span><span>{!t.active?"Archivada":available(t)?"Disponible":"No disponible: revisa categoria o cuenta"}</span>
        </div><div className="form-actions">
          <button type="button" className="btn btn-outline-primary" disabled={!available(t)||saving} onClick={()=>onUse(t)}>Usar plantilla</button>
          {t.active&&<><button type="button" className="btn btn-light" disabled={saving} onClick={()=>begin("edit",t)}>Editar plantilla</button>
          <button type="button" className="btn btn-outline-danger" disabled={saving} onClick={()=>begin("archive",t)}>Archivar plantilla</button></>}
        </div></li>)}</ul>:<p className="empty">No se encontraron plantillas.</p>;
    }}</ResourceView>
  </section>;
}
