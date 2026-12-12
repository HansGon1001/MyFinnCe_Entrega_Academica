import { useRef, useState, type FormEvent } from "react";
import { ErrorMessage, Field, Notice, ResourceView, movementLabels, readForm, value } from "../components/ui.tsx";
import { ApiError } from "../services/api.ts";
import { formatMoney, moneyInput, today } from "../services/money.ts";
import { useSession } from "../services/session.tsx";
import { accountTemplates, matchesSearch } from "../services/catalog.ts";
import { useResource } from "../services/useResource.ts";
import type { Account, AccountType, Category, MovementType } from "../types.ts";

const accountTypes: Record<AccountType, string> = { cash: "Efectivo", bank: "Banco", wallet: "Billetera" };

function AccountDetail({ account, onHistory }: { account: Account; onHistory: (id: string) => void }) {
  const { dataApi: api } = useSession();
  const resource = useResource((signal) => api.balance(account.id, signal), [account.id]);
  return <div className="catalog-detail">
    <p>Saldo de apertura {formatMoney(account.opening_balance)} · {account.opening_date}</p>
    <ResourceView resource={resource}>{(data) => <p><strong>Saldo actual {formatMoney(data.balance)}</strong></p>}</ResourceView>
    <button type="button" className="btn btn-outline-primary" onClick={() => onHistory(account.id)}>Ver historial de esta cuenta</button>
  </div>;
}

export function CatalogPage({ kind, items, onChange, onHistory }: {
  kind: "accounts" | "categories"; items: (Account | Category)[]; onChange: () => void; onHistory: (id: string) => void;
}) {
  const [action, setAction] = useState<"create" | "rename" | "archive" | null>(null);
  const [target, setTarget] = useState<Account | Category>();
  const [suggestion, setSuggestion] = useState<(typeof accountTemplates)[number]>();
  const [templateSearch, setTemplateSearch] = useState("");
  const [templateType, setTemplateType] = useState("");
  const [open, setOpen] = useState<string>();
  const [stateFilter, setStateFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");
  const [saving, setSaving] = useState(false);
  const busy = useRef(false);
  const session = useSession();
  const api = session.dataApi;
  const accounts = kind === "accounts";
  const singular = accounts ? "cuenta" : "categoría";
  const title = accounts ? "Cuentas" : "Categorías";
  const visible = items.filter((item) => (stateFilter === "all" || item.active === (stateFilter === "active"))
    && (!typeFilter || item.type === typeFilter));

  function begin(next: typeof action, item?: Account | Category) {
    setSuggestion(undefined);
    setAction(next);
    setTarget(item);
    setError(null);
    setNotice("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    const form = readForm(event);
    if (busy.current || !action) return;
    busy.current = true;
    setSaving(true);
    setError(null);
    try {
      if (action === "create") {
        const name = value(form, "name");
        const type = value(form, "type");
        if (accounts) {
          const opening_balance = moneyInput(value(form, "opening_balance"));
          await session.save(() => api.createAccount({ name, type: type as AccountType, opening_balance, currency: "COP",
            opening_date: value(form, "opening_date") }));
        } else {
          await session.save(() => api.createCategory({ name, type: type as MovementType }));
        }
      } else if (target) {
        await session.save(() => api.updateCatalog(kind, target.id, target.revision, action === "archive" ?
          { active: false } : { name: value(form, "name") }));
      }
      setNotice(action === "archive" ? "Registro archivado." : action === "rename" ? "Nombre actualizado." : "Registro creado.");
      setAction(null);
      onChange();
    } catch (reason) {
      setError(reason);
      if (reason instanceof ApiError && ["stale_revision", "archived"].includes(reason.detail?.code ?? "")) {
        setAction(null);
        onChange();
      }
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  return <>
    <header className="page-title"><div><h1>{title}</h1>
      <p>{accounts ? "Consulta y organiza las cuentas que usas para registrar movimientos." : "Organiza tus ingresos y gastos por categoría."}</p></div>
      <button type="button" className="btn btn-primary" onClick={() => begin("create")} disabled={saving}>+ Nueva {singular}</button></header>
    {accounts && !action && <section className="surface stack" aria-label="Cuentas sugeridas">
      <h2>Cuentas sugeridas</h2>
      <p className="small text-muted">Elige una plantilla y confirma tu saldo y fecha de apertura. No conecta con bancos.</p>
      <div className="form-grid">
        <Field label="Buscar plantilla"><input className="form-control" type="search" value={templateSearch} onChange={e=>setTemplateSearch(e.target.value)}/></Field>
        <Field label="Tipo de plantilla"><select className="form-select" value={templateType} onChange={e=>setTemplateType(e.target.value)}><option value="">Todas</option>{Object.entries(accountTypes).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></Field>
      </div>
      <ul className="record-list">{accountTemplates.filter(t=>(!templateType||t.type===templateType)&&matchesSearch(t.name+" "+accountTypes[t.type],templateSearch)).map(t=>
        <li className="catalog-line" key={t.code}><div className="record-details"><strong>{t.name}</strong><span>{accountTypes[t.type]}</span></div>
          <button type="button" className="btn btn-outline-primary" onClick={()=>{begin("create");setSuggestion(t);}}>Añadir {t.name}</button></li>)}</ul>
    </section>}
    {notice && <Notice>{notice}</Notice>}
    {error !== null && <ErrorMessage error={error} />}
    <div className={action ? "catalog-layout catalog-layout-editing" : "catalog-layout"}>
    {action && <section className="surface form-card">
      <h2>{action === "create" ? "Nueva " + singular : action === "rename" ? "Cambiar nombre" : "Archivar " + singular}</h2>
      <form key={action + (target?.id ?? "")} onSubmit={submit}>
        <fieldset disabled={saving} className="stack">
          {action === "archive" ? <p>¿Archivar {target?.name}? Su historial seguirá disponible. El archivo es definitivo.</p> :
            <Field label="Nombre"><input name="name" className="form-control" defaultValue={target?.name ?? suggestion?.name} required maxLength={accounts ? 120 : 100} /></Field>}
          {action === "create" && <>
            <Field label="Tipo"><select className="form-select" name="type" defaultValue={suggestion?.type}>
              {Object.entries(accounts ? accountTypes : movementLabels).map(([type, label]) => <option key={type} value={type}>{label}</option>)}
            </select></Field>
            {accounts && <div className="form-grid">
              <Field label="Saldo de apertura en COP"><input className="form-control" name="opening_balance" defaultValue={suggestion ? "" : "0"} inputMode="decimal" required /></Field>
              <Field label="Fecha de apertura"><input className="form-control" name="opening_date" type="date" defaultValue={today()} max={today()} required /></Field>
            </div>}
          </>}
          <div className="form-actions">
            <button className={action === "archive" ? "btn btn-danger" : "btn btn-primary"}>
              {saving ? "Guardando…" : action === "archive" ? "Confirmar archivo" : "Guardar"}</button>
            <button type="button" className="btn btn-light" onClick={() => begin(null)}>Cancelar</button>
          </div>
        </fieldset>
      </form>
    </section>}
    <section className="surface" aria-label={"Listado de " + title.toLowerCase()}>
      <div className="form-grid catalog-filters">
        <Field label="Estado"><select className="form-select" value={stateFilter} onChange={(event) => setStateFilter(event.target.value)}>
          <option value="all">Todos</option><option value="active">Activas</option><option value="archived">Archivadas</option>
        </select></Field>
        {!accounts && <Field label="Tipo"><select className="form-select" value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
          <option value="">Todos</option><option value="income">Ingreso</option><option value="expense">Gasto</option>
        </select></Field>}
      </div>
      {visible.length === 0 ? <p className="empty">No hay {title.toLowerCase()} en esta consulta.</p> :
        <ul className="record-list">{visible.map((item) => <li key={item.id} className="catalog-row">
          <div className="catalog-line">
            <div className="record-details"><strong className="record-name">{item.name}</strong>
              <span>{item.type in accountTypes ? accountTypes[item.type as AccountType] : movementLabels[item.type as MovementType]} · {item.active ? "Activa" : "Archivada"}</span></div>
            <div className="form-actions">
              {accounts && <button type="button" className="btn btn-light" aria-expanded={open === item.id}
                onClick={() => setOpen(open === item.id ? undefined : item.id)}>Saldo</button>}
              {item.active && <>
                <button type="button" className="btn btn-light" onClick={() => begin("rename", item)} disabled={saving}>Renombrar</button>
                <button type="button" className="btn btn-outline-danger" onClick={() => begin("archive", item)} disabled={saving}>Archivar</button>
              </>}
            </div>
          </div>
          {"opening_balance" in item && open === item.id && <AccountDetail account={item} onHistory={onHistory} />}
        </li>)}</ul>}
    </section>
    </div>
  </>;
}
