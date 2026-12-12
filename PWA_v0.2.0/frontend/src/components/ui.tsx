import { useEffect, useRef, type FormEvent, type ReactNode } from "react";
import type { Account, Category, Movement, MovementFilters, MovementType } from "../types.ts";
import { ApiError } from "../services/api.ts";
import { formatMoney } from "../services/money.ts";

export const movementLabels: Record<MovementType, string> = { income: "Ingreso", expense: "Gasto" };
const fieldLabels: Record<string, string> = {
  name: "Nombre", type: "Tipo", opening_date: "Fecha de apertura", opening_balance: "Saldo de apertura",
  amount: "Importe", effective_date: "Fecha del movimiento", category_id: "Categoría", account_id: "Cuenta",
  description: "Descripción", from: "Desde", to: "Hasta",
};

export function Notice({ children }: { children: ReactNode }) {
  return <p className="alert alert-success" role="status">{children}</p>;
}

export function ErrorMessage({ error, retry }: { error: unknown; retry?: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.focus(); }, [error]);
  const fields = error instanceof ApiError ? Object.keys(error.detail?.fields ?? {}).filter((name) => fieldLabels[name]) : [];
  return <div className="alert alert-danger" ref={ref} tabIndex={-1} role="alert">
    <p className="mb-0">{error instanceof Error ? error.message : "Ocurrió un error inesperado."}</p>
    {fields.length > 0 && <p className="mb-0">Revisa {fields.map((name) => fieldLabels[name]).join(", ")}.</p>}
    {retry && <button className="btn btn-sm btn-outline-danger mt-2" type="button" onClick={retry}>Volver a consultar</button>}
  </div>;
}

export function ResourceView<T>({ resource, children }: {
  resource: { result: { state: "loading" } | { state: "loaded"; data: T } | { state: "error"; error: unknown }; reload: () => void };
  children: (data: T) => ReactNode;
}) {
  if (resource.result.state === "loading") return <p className="surface text-secondary" role="status">Cargando…</p>;
  if (resource.result.state === "error") return <ErrorMessage error={resource.result.error} retry={resource.reload} />;
  return children(resource.result.data);
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}

export function readForm(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return new FormData(event.currentTarget);
}

export function value(form: FormData, name: string) {
  return String(form.get(name) ?? "");
}

export function Filters({ accounts, categories, filters, onApply }: {
  accounts: Account[]; categories: Category[]; filters: MovementFilters; onApply: (filters: MovementFilters) => void;
}) {
  return <form className="filter-bar" onSubmit={(event) => {
    const data = readForm(event);
    onApply({ from: value(data, "from"), to: value(data, "to"), type: value(data, "type"),
      account_id: value(data, "account_id"), category_id: value(data, "category_id") });
  }} onReset={() => onApply({})}>
    <Field label="Desde"><input className="form-control" type="date" name="from" defaultValue={filters.from} /></Field>
    <Field label="Hasta"><input className="form-control" type="date" name="to" defaultValue={filters.to} /></Field>
    <Field label="Cuenta"><select className="form-select" name="account_id" defaultValue={filters.account_id}>
      <option value="">Todas</option>
      {accounts.map((account) => <option key={account.id} value={account.id}>{account.name}{account.active ? "" : " (archivada)"}</option>)}
    </select></Field>
    <Field label="Categoría"><select className="form-select" name="category_id" defaultValue={filters.category_id}>
      <option value="">Todas</option>
      {categories.map((category) => <option key={category.id} value={category.id}>{category.name} · {movementLabels[category.type]}{category.active ? "" : " (archivada)"}</option>)}
    </select></Field>
    <Field label="Tipo"><select className="form-select" name="type" defaultValue={filters.type}>
      <option value="">Todos</option><option value="income">Ingresos</option><option value="expense">Gastos</option>
    </select></Field>
    <div className="form-actions">
      <button className="btn btn-primary" type="submit">Aplicar</button>
      <button className="btn btn-light" type="reset">Limpiar</button>
    </div>
  </form>;
}

export function MovementList({ movements, onDetail }: { movements: Movement[]; onDetail: (id: string) => void }) {
  if (!movements.length) return <p className="empty">No hay movimientos para esta consulta.</p>;
  return <ul className="record-list">{movements.map((item) =>
    <li key={item.id} className="record-row">
      <span aria-hidden="true" className={"direction " + item.type}>{item.type === "income" ? "↗" : "↘"}</span>
      <div className="record-details">
        <button type="button" className="text-action record-name" onClick={() => onDetail(item.id)}>{item.description}</button>
        <span>{item.category_name} · {item.account_name}</span>
      </div>
      <div className="record-amount">
        <strong className={item.type}>{item.type === "income" ? "+" : "−"}{formatMoney(item.amount)}</strong>
        <span>{item.effective_date}</span>
      </div>
    </li>
  )}</ul>;
}
