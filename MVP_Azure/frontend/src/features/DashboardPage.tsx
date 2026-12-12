import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Filters, MovementList, ResourceView } from "../components/ui.tsx";
import { useSession } from "../services/session.tsx";
import { cents, formatMoney, visualRatio } from "../services/money.ts";
import { useResource } from "../services/useResource.ts";
import type { Account, Category, CategoryExpense, CategoryRoot, Dashboard, Day, MovementFilters, User } from "../types.ts";

const chartColors = ["#6941d9", "#c15b23", "#16748c", "#a64475", "#7660b0"];

function FlowPlot({ days, scale }: { days: Day[]; scale: bigint }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext("2d");
    if (!element || !context) return;
    const draw = () => {
      const width = Math.max(1, element.clientWidth);
      const height = element.clientHeight;
      const ratio = window.devicePixelRatio || 1;
      element.width = width * ratio;
      element.height = height * ratio;
      context.scale(ratio, ratio);
      const baseline = height - 23;
      const chartWidth = width - 28;
      context.strokeStyle = "#e2e4ee";
      context.setLineDash([3, 4]);
      for (let step = 0; step < 5; step++) {
        const y = 9 + (baseline - 9) * step / 4;
        context.beginPath();
        context.moveTo(7, y);
        context.lineTo(width - 7, y);
        context.stroke();
      }
      context.setLineDash([]);
      const x = (index: number) => 14 + (days.length === 1 ? chartWidth / 2 : index * chartWidth / (days.length - 1));
      for (const [field, color] of [["income", chartColors[0]], ["expense", chartColors[1]]] as const) {
        const y = (day: Day) => baseline - (baseline - 9) * visualRatio(cents(day[field]), scale);
        context.strokeStyle = context.fillStyle = color;
        context.lineWidth = 2;
        context.beginPath();
        if (days.length === 1) {
          context.arc(x(0), y(days[0]), 4, 0, 2 * Math.PI);
          context.fill();
        } else {
          days.forEach((day, index) => { if (index === 0) context.moveTo(x(index), y(day)); else context.lineTo(x(index), y(day)); });
          context.stroke();
        }
      }
      context.fillStyle = "#475467";
      context.font = "11px system-ui";
      context.textAlign = "center";
      const step = Math.max(1, Math.ceil(days.length / Math.max(1, Math.floor(width / 64))));
      for (let index = 0; index < days.length; index += step) {
        const label = days[index].date.slice(5).split("-").reverse().join("/");
        context.fillText(label, x(index), height - 5);
      }
    };
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(element);
    return () => observer.disconnect();
  }, [days, scale]);
  return <canvas className="flow-plot" ref={canvas} aria-hidden="true" />;
}

function Charts({ data }: { data: Dashboard }) {
  const flowScale = data.by_day.flatMap((day) => [day.income, day.expense]).reduce((max, amount) => {
    const value = cents(amount);
    return value > max ? value : max;
  }, 0n);
  const totalExpense = cents(data.expense);
  let accumulated = 0n;
  const roots = data.category_totals_by_root?.filter(c=>c.type==="expense");
  const expenseGroups: (CategoryExpense | CategoryRoot)[] = roots ?? data.expenses_by_category;
  const segments = expenseGroups.map((item, index) => {
    const start = visualRatio(accumulated, totalExpense) * 100;
    accumulated += cents(item.amount);
    const end = visualRatio(accumulated, totalExpense) * 100;
    return chartColors[index % chartColors.length] + " " + start + "% " + end + "%";
  });
  return <div className="dashboard-grid">
    <section className="surface" aria-labelledby="flow">
      <h2 id="flow">Flujo de dinero</h2>
      {data.by_day.length ? <>
        <FlowPlot days={data.by_day} scale={flowScale} />
        <div className="legend"><span><i className="income-bar" /> Ingresos</span><span><i className="expense-bar" /> Gastos</span></div>
        <details className="chart-data"><summary>Ver datos del flujo</summary>
          <div className="table-responsive"><table className="table">
            <thead><tr><th scope="col">Fecha</th><th scope="col">Ingresos</th><th scope="col">Gastos</th></tr></thead>
            <tbody>{data.by_day.map((day) => <tr key={day.date}><th scope="row">{day.date}</th><td>{formatMoney(day.income)}</td><td>{formatMoney(day.expense)}</td></tr>)}</tbody>
          </table></div>
        </details>
      </> : <p className="empty">Sin flujos en el período consultado.</p>}
    </section>
    <section className="surface" aria-labelledby="categories">
      <h2 id="categories">Gastos por categoría</h2>
      {expenseGroups.length ? <>
        <p className="chart-total">{formatMoney(data.expense)}</p>
        <div className="category-chart">
          <div className="donut" style={{ background: "conic-gradient(" + segments.join(",") + ")" }} aria-hidden="true" />
          <ul className="distribution">{expenseGroups.map((item, index) =>
            <li key={item.category_id}>
              <i className="category-key" style={{ backgroundColor: chartColors[index % chartColors.length] }} aria-hidden="true" />
              <div><span>{item.name}{roots?.some(other=>other.category_id!==item.category_id&&other.name===item.name) && "fixed" in item ? (item.fixed?" · Predefinida":" · Personalizada"):""}</span><strong>{formatMoney(item.amount)}</strong>{"children" in item && item.children.length>0 && <details><summary>Ver subcategorías</summary><ul className="list-unstyled small">{cents(item.direct_amount)>0n&&<li>Sin subcategoría: {formatMoney(item.direct_amount)}</li>}{item.children.map(c=><li key={c.category_id}>{c.name}: {formatMoney(c.amount)}</li>)}</ul></details>}</div>
            </li>
          )}</ul>
        </div>
      </> : <p className="empty">Sin gastos por categoría.</p>}
    </section>
  </div>;
}

export function DashboardPage({ user, accounts, categories, onDetail }: {
  user: User; accounts: Account[]; categories: Category[]; onDetail: (id: string) => void;
}) {
  const [filters, setFilters] = useState<MovementFilters>({});
  const { dataApi: api } = useSession();
  const resource = useResource((signal) => api.dashboard(filters, signal), [filters]);
  return <>
    <header className="page-title">
      <div><h1>Resumen financiero</h1><p>Hola, {user.name}. Consulta tus saldos y movimientos.</p></div>
      <Link className="btn btn-primary dashboard-desktop-action" to="/movimientos/nuevo">+ Nuevo movimiento</Link>
    </header>
    <section className="surface filter-surface" aria-label="Filtros del resumen">
      <Filters key={JSON.stringify(filters)} accounts={accounts} categories={categories} filters={filters} onApply={setFilters} />
    </section>
    <ResourceView resource={resource}>{(data) => <div className="dashboard-data">
      <div className="metrics">
        <article className="metric surface metric-primary"><h2>{filters.account_id ? "Saldo actual de la cuenta" : "Saldo actual total"}</h2>
          <strong>{formatMoney(data.balance)}</strong><p>Incluye el saldo de apertura</p>
          <div className="mobile-flow"><span className="income">Ingresos {formatMoney(data.income)}</span>
            <span className="expense">Gastos {formatMoney(data.expense)}</span></div>
          <Link className="btn btn-primary dashboard-mobile-action" to="/movimientos/nuevo">+ Nuevo movimiento</Link>
        </article>
        <article className="metric surface"><h2>Ingresos filtrados</h2><strong>{formatMoney(data.income)}</strong></article>
        <article className="metric surface"><h2>Gastos filtrados</h2><strong>{formatMoney(data.expense)}</strong></article>
        <article className="metric surface"><h2>Balance del período</h2><strong>{formatMoney(data.net)}</strong></article>
      </div>
      <Charts data={data} />
      {!!data.category_totals_by_root?.some(c=>c.type==="income")&&<section className="surface"><h2>Ingresos por categoría</h2>
        <ul className="record-list">{data.category_totals_by_root.filter(c=>c.type==="income").map(root=><li key={root.category_id} className="catalog-row">
          <details><summary>{root.name} · {formatMoney(root.amount)}</summary>{cents(root.direct_amount)>0n&&<p>Sin subcategoría: {formatMoney(root.direct_amount)}</p>}
            <ul>{root.children.map(c=><li key={c.category_id}>{c.name}: {formatMoney(c.amount)}</li>)}</ul></details>
        </li>)}</ul></section>}
      <div className="dashboard-grid lower-grid">
        <section className="surface">
          <div className="section-heading"><h2>Movimientos recientes</h2><Link to="/movimientos">Ver historial</Link></div>
          <MovementList movements={data.recent} onDetail={onDetail} categories={categories} />
        </section>
        <section className="surface">
          <div className="section-heading"><h2>Saldo por cuenta</h2><Link to="/cuentas">Ver cuentas</Link></div>
          {data.accounts.length ? <ul className="record-list">{data.accounts.map((account) =>
            <li key={account.account_id} className="simple-row"><span>{account.name}{account.active ? "" : " · Archivada"}</span><strong>{formatMoney(account.balance)}</strong></li>
          )}</ul> : <p className="empty">Aún no hay cuentas.</p>}
        </section>
      </div>
    </div>}</ResourceView>
  </>;
}
