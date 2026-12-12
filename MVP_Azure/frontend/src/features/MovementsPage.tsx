import { useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Field, Filters, MovementList, ResourceView, ErrorMessage, Notice, movementLabels, readForm, value } from "../components/ui.tsx";

import { categoryPath, eligible, matchesSearch, movementCategoryPath, movementTemplates } from "../services/catalog.ts";
import { formatMoney, moneyInput, today } from "../services/money.ts";
import { useSession } from "../services/session.tsx";
import { useResource } from "../services/useResource.ts";
import { MovementTemplates } from "./MovementTemplates.tsx";
import type { Account, Category, MovementFilters, MovementType, MovementTemplate } from "../types.ts";

function MovementDetail({ id, close, categories }: { id: string; close: () => void; categories: Category[] }) {
  const { dataApi: api } = useSession();
  const resource = useResource((signal) => api.movement(id, signal), [id]);
  return <ResourceView resource={resource}>{(item) => <section className="surface">
    <h2>{item.description}</h2>
    <dl className="profile-data">
      <dt>Tipo</dt><dd>{movementLabels[item.type]}</dd>
      <dt>Importe</dt><dd>{formatMoney(item.amount)}</dd>
      <dt>Fecha</dt><dd>{item.effective_date}</dd>
      <dt>Cuenta</dt><dd>{item.account_name}</dd>
      <dt>Categoría</dt><dd>{movementCategoryPath(item,categories)}</dd>
    </dl>
    <button className="btn btn-light" type="button" onClick={close}>Cerrar detalle</button>
  </section>}</ResourceView>;
}

export function MovementsPage({ accounts, categories, initialAccount, initialDetail }: {
  accounts: Account[]; categories: Category[]; initialAccount?: string; initialDetail?: string;
}) {
  const location = useLocation();
  const [filters, setFilters] = useState<MovementFilters>({ account_id: initialAccount });
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState(initialDetail);
  const { dataApi: api } = useSession();
  const resource = useResource((signal) => api.movements(filters, String(page), signal), [filters, page]);
  const session = useSession();
  const [reconciled, setReconciled] = useState(false);
  return <>
    <header className="page-title"><div><h1>Historial de movimientos</h1><p>Consulta tus ingresos y gastos registrados.</p></div>
      <Link className="btn btn-primary" to="/movimientos/nuevo">+ Nuevo movimiento</Link></header>
    {location.state?.created && <Notice>Movimiento registrado.</Notice>}
    {reconciled && <Notice>Verificación cerrada. Ya puedes registrar otro movimiento.</Notice>}
    {session.uncertain && <section className="surface reconciliation">
      <h2>Verifica el último registro</h2>
      <p>Se perdió la respuesta. Busca el movimiento por cuenta y fecha. Si ya aparece, cierra la verificación. Si necesitas reenviar exactamente los mismos datos, usa la opción de reintento.</p>
      <div className="form-actions">
        <button className="btn btn-outline-primary" onClick={() => { session.clearAttempt(); setReconciled(true); }}>Ya concilié el registro</button>
        <Link className="btn btn-light" to="/movimientos/nuevo" state={{ retry: true }}>Reintentar con la misma clave</Link>
      </div>
    </section>}
    {detail && <MovementDetail key={detail} id={detail} categories={categories} close={() => setDetail(undefined)} />}
    <section className="surface" aria-label="Filtros del historial">
      <Filters key={JSON.stringify(filters)} accounts={accounts} categories={categories} filters={filters} onApply={(next) => { setFilters(next); setPage(1); }} />
    </section>
    <section className="surface" aria-label="Resultados del historial">
      <ResourceView resource={resource}>{(results) => <>
        <p className="list-count">{results.count} {results.count === 1 ? "movimiento" : "movimientos"}</p>
        <MovementList movements={results.results} onDetail={setDetail} categories={categories} />
        {(results.previous || results.next) && <nav aria-label="Páginas del historial" className="pagination-controls">
          <button className="btn btn-light" disabled={!results.previous} onClick={() => setPage(page - 1)}>Anterior</button>
          <span>Página {page}</span>
          <button className="btn btn-light" disabled={!results.next} onClick={() => setPage(page + 1)}>Siguiente</button>
        </nav>}
      </>}</ResourceView>
    </section>
  </>;
}

export function MovementForm({ accounts, categories }: { accounts: Account[]; categories: Category[] }) {
  const [type, setType] = useState<MovementType>("income");
  const [accountId, setAccountId] = useState("");
  const [categoryId,setCategoryId] = useState("");
  const [categorySearch,setCategorySearch] = useState("");
  const [description,setDescription] = useState("");
  const [templateNotice,setTemplateNotice] = useState("");
  const [showTemplates,setShowTemplates] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const busy = useRef(false);
  const navigate = useNavigate();
  const location = useLocation();
  const session = useSession();
  const availableAccounts = accounts.filter((account) => account.active);
  const availableCategories = categories.filter((category) => eligible(category) && category.type === type);
  const account = availableAccounts.find((item) => item.id === accountId);
  const retry = session.uncertain && location.state?.retry === true;

  function useTemplate(t:MovementTemplate) {
    const c=categories.find(c=>c.id===t.category_id&&eligible(c)&&c.type===t.type);
    if(!t.active||!t.available||!c||(t.account_id&&!availableAccounts.some(a=>a.id===t.account_id))){
      setTemplateNotice("La plantilla no esta disponible. Revisa sus referencias.");return;
    }
    setType(t.type);setCategoryId(t.category_id);setCategorySearch("");setDescription(t.description);
    if(t.account_id)setAccountId(t.account_id);
    setShowTemplates(false);setTemplateNotice("Plantilla aplicada. Confirma cuenta, importe y fecha antes de registrar.");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    const form = readForm(event);
    if (busy.current || session.uncertain && !retry) return;
    busy.current = true;
    setSaving(true);
    setError(null);
    try {
      await session.saveMovement({
        account_id: value(form, "account_id"), category_id: value(form, "category_id"), type,
        amount: moneyInput(value(form, "amount"), true), currency: "COP",
        effective_date: value(form, "effective_date"), description: value(form, "description"),
      });
      navigate("/movimientos", { replace: true, state: { created: true } });
    } catch (reason) {
      setError(reason);
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  return <>
    <header className="page-title"><div><h1>Nuevo movimiento</h1><p>Registra un ingreso o un gasto.</p></div></header>
    {!retry&&!session.uncertain&&<div className="form-actions"><button type="button" className="btn btn-outline-primary" aria-expanded={showTemplates} onClick={()=>setShowTemplates(v=>!v)}>{showTemplates?"Cerrar mis plantillas":"Mis plantillas"}</button></div>}
    {showTemplates&&!retry&&!session.uncertain&&<MovementTemplates accounts={accounts} categories={categories} onUse={useTemplate}/>}
    <section className="surface form-card">
      {session.uncertain && !retry ? <p>Verifica el último registro en el <Link to="/movimientos">historial</Link> antes de continuar.</p> :
      <form onSubmit={submit}>
        {error !== null && <ErrorMessage error={error} />}
        {retry && <p className="alert alert-warning">Vuelve a ingresar exactamente los datos de la solicitud que verificaste.</p>}
        <fieldset disabled={saving} className="stack">
          <legend className="form-section-title">Datos del movimiento</legend>
          {!retry && <section className="stack" aria-label="Movimientos rápidos">
            <h2 className="h6">Movimientos rápidos</h2>
            <div className="form-actions">{movementTemplates.map(t=><button type="button" className="btn btn-outline-primary" key={t.code} onClick={()=>{
              const c=categories.find(c=>c.template_code===t.code && eligible(c));
              if(!c){setTemplateNotice("La categoría de esta plantilla no está disponible. Selecciona otra.");return;}
              setType(c.type);setCategoryId(c.id);setCategorySearch("");setDescription(t.name);setTemplateNotice("Confirma cuenta, importe y fecha antes de registrar.");
            }}>{t.name}</button>)}</div>
            {templateNotice&&<p role="status" className="small mb-0">{templateNotice}</p>}
          </section>}
          <Field label="Tipo"><select className="form-select" value={type} onChange={(event) => {setType(event.target.value as MovementType);setCategoryId("");setCategorySearch("");}}>
            <option value="income">Ingreso</option><option value="expense">Gasto</option>
          </select></Field>
          <Field label="Cuenta"><select className="form-select" name="account_id" value={accountId} onChange={(event) => setAccountId(event.target.value)} required>
            <option value="">Selecciona una cuenta</option>
            {availableAccounts.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
          </select></Field>
          {!availableAccounts.length && <p className="mb-0"><Link to="/cuentas">Crea una cuenta</Link> para registrar un movimiento.</p>}
          <Field label="Buscar categoría o subcategoría"><input className="form-control" type="search" value={categorySearch} onChange={e=>setCategorySearch(e.target.value)} placeholder="Buscar por nombre o ruta"/></Field>
          <Field label="Categoría"><select className="form-select" name="category_id" required value={categoryId} onChange={e=>setCategoryId(e.target.value)}>
            <option value="">Selecciona una categoría</option>
            {availableCategories.filter(c=>c.id===categoryId||matchesSearch(categoryPath(c,categories),categorySearch)).map(item=><option value={item.id} key={item.id}>{categoryPath(item,categories)}</option>)}
          </select></Field>
          {!availableCategories.length && <p className="mb-0"><Link to="/categorias">Crea una categoría</Link> para este tipo.</p>}
          <div className="form-grid">
            <Field label="Importe en COP"><input className="form-control" name="amount" inputMode="decimal" required /></Field>
            <Field label="Fecha del movimiento"><input className="form-control" name="effective_date" type="date" defaultValue={today()} min={account?.opening_date} max={today()} required /></Field>
          </div>
          <Field label="Descripción"><input className="form-control" name="description" value={description} onChange={e=>setDescription(e.target.value)} required maxLength={500} /></Field>
          {retry && <label><input type="checkbox" required /> Confirmo que reingresé los mismos datos.</label>}
          <div className="form-actions"><button className="btn btn-primary" disabled={!availableAccounts.length || !availableCategories.length}>
            {saving ? "Guardando…" : retry ? "Reintentar registro" : "Registrar movimiento"}</button>
            <Link className="btn btn-light" to="/movimientos">Cancelar</Link>
          </div>
        </fieldset>
      </form>}
    </section>
  </>;
}
