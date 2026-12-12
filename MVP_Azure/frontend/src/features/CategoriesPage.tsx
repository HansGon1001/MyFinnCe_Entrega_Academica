import { useRef, useState, type FormEvent } from "react";
import { ErrorMessage, Field, Notice, readForm, value } from "../components/ui.tsx";
import { categoryPath, eligible, matchesSearch } from "../services/catalog.ts";
import { useSession } from "../services/session.tsx";
import type { Category, MovementType } from "../types.ts";

export function CategoriesPage({items,onChange}: {items:Category[];onChange:()=>void}) {
  const session = useSession();
  const [type,setType] = useState<MovementType>("expense");
  const [query,setQuery] = useState("");
  const [state,setState] = useState("all");
  const [expanded,setExpanded] = useState<string[]>([]);
  const [action,setAction] = useState<"create"|"rename"|"archive"|"hide"|"show"|null>(null);
  const [target,setTarget] = useState<Category>();
  const [formType,setFormType] = useState<MovementType>("expense");
  const [parentId,setParentId] = useState("");
  const [error,setError] = useState<unknown>(null);
  const [notice,setNotice] = useState("");
  const [saving,setSaving] = useState(false);
  const busy = useRef(false);
  const roots = items.filter(c=>!c.parent_id && c.type===type);
  const order = (a:Category,b:Category)=>Number(!!b.fixed)-Number(!!a.fixed) ||
    (a.display_order??10000)-(b.display_order??10000) || a.name.localeCompare(b.name,"es");
  const stateMatches = (c:Category)=>state==="all" || eligible(c)===(state==="active");
  const groups = [...roots].sort(order).map(root=>{
    const rootMatch=matchesSearch(categoryPath(root,items),query);
    const children=items.filter(c=>c.parent_id===root.id && stateMatches(c) &&
      (rootMatch || matchesSearch(categoryPath(c,items),query))).sort(order);
    return {root,children,visible:stateMatches(root)&&rootMatch || children.length>0};
  }).filter(g=>g.visible);
  const parents=items.filter(c=>!c.parent_id && c.type===formType && eligible(c)).sort(order);
  function begin(next:typeof action,item?:Category) {
    setAction(next);setTarget(item);setError(null);setNotice("");
    if(next==="create"){setFormType(item?.type??type);setParentId(item?.id??"");}
  }
  async function submit(event:FormEvent<HTMLFormElement>) {
    const data=readForm(event);
    if(busy.current||!action)return;
    busy.current=true;setSaving(true);setError(null);
    try {
      if(action==="create"){
        await session.save(()=>session.dataApi.createCategory({name:value(data,"name"),type:formType,parent_id:parentId||null}));
        setType(formType);setQuery("");setState("all");
        if(parentId)setExpanded(old=>Array.from(new Set([...old,parentId])));
      } else if(target) {
        await session.save(()=>session.dataApi.updateCatalog("categories",target.id,target.revision,
          action==="rename"?{name:value(data,"name")}:{active:action==="show"}));
      }
      setNotice(action==="create"?"Registro creado.":action==="rename"?"Nombre actualizado.":action==="show"?"Categoría visible.":action==="hide"?"Categoría oculta.":"Registro archivado.");
      setAction(null);onChange();
    } catch(reason){setError(reason);}
    finally{busy.current=false;setSaving(false);}
  }
  function actions(c:Category) {
    return <div className="form-actions">
      {!c.parent_id && eligible(c) && <button type="button" className="btn btn-light" disabled={saving} onClick={()=>begin("create",c)}>+ Subcategoría</button>}
      {!c.fixed && c.active && <button type="button" className="btn btn-light" disabled={saving} onClick={()=>begin("rename",c)}>Renombrar</button>}
      {c.fixed ? <button type="button" className="btn btn-light" disabled={saving} onClick={()=>begin(c.active?"hide":"show",c)}>{c.active?"Ocultar":"Mostrar"}</button> :
        c.active && <button type="button" className="btn btn-outline-danger" disabled={saving} onClick={()=>begin("archive",c)}>Archivar</button>}
    </div>;
  }
  function row(c:Category,root=false,opened=false,toggle?:()=>void) {
    return <div className="catalog-line">
      <div className="record-details">
        {root?<button type="button" className="text-action record-name" aria-expanded={opened} onClick={toggle}>{c.name}</button>:<strong className="record-name">{c.name}</strong>}
        <span>{c.fixed?"Predefinida":"Personalizada"} · {c.active?(eligible(c)?"Activa":"No disponible por categoría principal"):c.fixed?"Oculta":"Archivada"}</span>
      </div>{actions(c)}
    </div>;
  }
  return <>
    <header className="page-title"><div><h1>Categorías</h1><p>Organiza tus ingresos y gastos por categoría y subcategoría.</p></div>
      <button type="button" className="btn btn-primary" disabled={saving} onClick={()=>begin("create")}>+ Nueva categoría</button></header>
    {notice&&<Notice>{notice}</Notice>}
    {error!==null&&<ErrorMessage error={error}/>}
    <section className="surface stack" aria-label="Buscar categorías">
      <div className="form-actions" aria-label="Tipo de categoría">{(["income","expense"] as const).map(t=><button key={t} type="button" className={"btn "+(type===t?"btn-primary":"btn-light")} aria-pressed={type===t} onClick={()=>setType(t)}>{t==="income"?"Ingresos":"Gastos"}</button>)}</div>
      <div className="form-actions"><Field label="Buscar categoría o subcategoría"><input className="form-control" type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Ej. combustible, educación"/></Field>
        {query&&<button type="button" className="btn btn-light" onClick={()=>setQuery("")}>Limpiar búsqueda</button>}</div>
      <Field label="Estado"><select className="form-select" value={state} onChange={e=>setState(e.target.value)}><option value="all">Todas</option><option value="active">Disponibles</option><option value="inactive">Ocultas o archivadas</option></select></Field>
      <p className="small text-muted mb-0" role="status">{groups.length} categorías principales coincidentes.</p>
    </section>
    {action&&<section className="surface form-card"><h2>{action==="create"?(parentId?"Nueva subcategoría":"Nueva categoría"):action==="rename"?"Cambiar nombre":action==="show"?"Mostrar categoría":action==="hide"?"Ocultar categoría":"Archivar categoría"}</h2>
      <form key={action+(target?.id??"")} onSubmit={submit}><fieldset className="stack" disabled={saving}>
        {(action==="create"||action==="rename")?<Field label="Nombre"><input className="form-control" name="name" required maxLength={100} defaultValue={action==="rename"?target?.name:""}/></Field>:
          <p>{action==="show"?"Mostrar":action==="hide"?"Ocultar":"Archivar"} {target?.name}. Su historial seguirá disponible.</p>}
        {action==="create"&&<>
          <Field label="Tipo"><select name="type" className="form-select" value={formType} onChange={e=>{setFormType(e.target.value as MovementType);setParentId("");}}><option value="income">Ingreso</option><option value="expense">Gasto</option></select></Field>
          <Field label="Categoría principal (opcional)"><select className="form-select" value={parentId} onChange={e=>setParentId(e.target.value)}><option value="">Crear categoría principal</option>{parents.map(c=><option key={c.id} value={c.id}>{categoryPath(c,items)}</option>)}</select></Field>
        </>}
        <div className="form-actions"><button className="btn btn-primary">{saving?"Guardando…":action==="archive"?"Confirmar archivo":"Guardar"}</button><button type="button" className="btn btn-light" onClick={()=>begin(null)}>Cancelar</button></div>
      </fieldset></form>
    </section>}
    <section className="surface" aria-label="Listado de categorías">
      {!groups.length?<p className="empty">No se encontraron categorías.</p>:<ul className="record-list">{groups.map(({root,children})=>{
        const opened=!!query||state!=="all"||expanded.includes(root.id);
        return <li className="catalog-row" key={root.id}>{row(root,true,opened,()=>setExpanded(old=>old.includes(root.id)?old.filter(x=>x!==root.id):[...old,root.id]))}
          {opened&&children.length>0&&<ul className="record-list ms-3 ps-2 border-start">{children.map(c=><li className="catalog-row" key={c.id}>{row(c)}</li>)}</ul>}
        </li>;
      })}</ul>}
    </section>
  </>;
}
