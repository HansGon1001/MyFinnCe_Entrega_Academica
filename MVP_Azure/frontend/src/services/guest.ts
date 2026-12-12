import type { Account, Category, Dashboard, Movement, MovementInput, MovementFilters, User, MovementTemplate, TemplateInput } from "../types.ts";
import type { api } from "./api.ts";
import { cents, moneyInput, today } from "./money.ts";
import { seedGuestCatalog } from "./catalog.ts";

export type DataApi = Pick<typeof api, "accounts" | "categories" | "balance" | "dashboard" | "movements" | "movement" | "createAccount" | "createCategory" | "updateCatalog" | "createMovement" | "movementTemplates" | "createTemplate" | "updateTemplate">;

const decimal = (value: bigint) => {
  const abs = value < 0n ? -value : value;
  return (value < 0n ? "-" : "") + String(abs / 100n) + "." + String(abs % 100n).padStart(2, "0");
};
const sum = (values: bigint[]) => values.reduce((a, b) => a + b, 0n);
function nameValue(value: string, max: number) {
  const name = value.trim();
  if (!name || name.length > max) throw new Error("Ingresa un nombre válido.");
  return name;
}
function validDate(value: string) {
  const parsed = new Date(value + "T00:00:00Z");
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(parsed.valueOf()) && parsed.toISOString().slice(0, 10) === value && value <= today();
}

export function createGuest() {
  const user: User = { id: "guest-" + crypto.randomUUID(), name: "Invitado", email: "Sin cuenta" };
  let active = true;
  const accounts: Account[] = [];
  const categories: Category[] = seedGuestCatalog();
  const movements: Movement[] = [];
  const templates: MovementTemplate[] = [];
  const operations = new Map<string, { payload: string; movement: Movement }>();
  const check = () => { if (!active) throw new Error("La demostración ha finalizado."); };
  function find<T extends {id: string}>(items: T[], id: string): T {
    check();
    const item = items.find(x => x.id === id);
    if (!item) throw new Error("El registro no existe en esta demostración.");
    return item;
  }
  function balance(id: string) {
    const account = find(accounts, id);
    return cents(account.opening_balance) + sum(movements.filter(m => m.account_id === id).map(m => (m.type === "income" ? 1n : -1n) * cents(m.amount)));
  }
  function effective(c: Category) {
    return c.active && (!c.parent_id || find(categories, c.parent_id).active);
  }
  function categoryView(c: Category): Category {
    return { ...c, effective_active: effective(c), parent_name: c.parent_id ? find(categories,c.parent_id).name : null };
  }
  function current(movement: Movement): Movement {
    const c = find(categories, movement.category_id);
    const parent = c.parent_id ? find(categories,c.parent_id) : undefined;
    return { ...movement, account_name: find(accounts, movement.account_id).name, category_name:c.name,
      category_parent_id:c.parent_id ?? null, category_parent_name:parent?.name ?? null,
      category_fixed:!!c.fixed, category_parent_fixed:parent ? !!parent.fixed : null };
  }
  function filtered(filters: MovementFilters) {
    check();
    if (filters.account_id) find(accounts, filters.account_id);
    if (filters.category_id) find(categories, filters.category_id);
    if (filters.category_scope && (!filters.category_id || !["exact","subtree"].includes(filters.category_scope))) throw new Error("Filtro de categoría inválido.");
    if (filters.from && filters.to && filters.from > filters.to) throw new Error("El intervalo de fechas no es válido.");
    return movements.filter(m => (!filters.account_id || m.account_id === filters.account_id) &&
      (!filters.category_id || m.category_id === filters.category_id || (filters.category_scope === "subtree" && find(categories,m.category_id).parent_id === filters.category_id)) && (!filters.type || m.type === filters.type) &&
      (!filters.from || m.effective_date >= filters.from) && (!filters.to || m.effective_date <= filters.to))
      .sort((a, b) => b.effective_date.localeCompare(a.effective_date) || b.created_at.localeCompare(a.created_at) || b.id.localeCompare(a.id));
  }
  function ensureCapacity(items: unknown[]) {
    if (items.length >= 1000) throw new Error("Límite de la demostración alcanzado (1.000 registros por colección).");
  }
  function categoryName(name: string, type: Category["type"], parentId: string | null, id?: string) {
    if (categories.some(c => c.id !== id && c.name.toLowerCase() === name.toLowerCase() && c.type === type &&
        (c.parent_id ?? null) === parentId)) throw new Error("Ya existe una categoría con ese nombre y tipo.");
  }
  function templateView(t: MovementTemplate): MovementTemplate {
    return { ...t, available: t.active && effective(find(categories,t.category_id)) &&
      (!t.account_id || find(accounts,t.account_id).active) };
  }
  function validatedTemplate(input: TemplateInput, id?: string): TemplateInput {
    const name = nameValue(input.name,100);
    const description = nameValue(input.description,500);
    const category = find(categories,input.category_id);
    if (!effective(category) || category.type !== input.type ||
        (input.account_id && !find(accounts,input.account_id).active)) throw new Error("Cuenta o categoria no disponible.");
    if (templates.some(t=>t.id!==id && t.name.toLowerCase()===name.toLowerCase())) throw new Error("Ya existe una plantilla con ese nombre.");
    return {name,description,type:input.type,category_id:input.category_id,account_id:input.account_id || null};
  }
  const dataApi: DataApi = {
    accounts: async () => { check(); return accounts.map(a => ({ ...a })).sort((a,b) => a.name.localeCompare(b.name)); },
    categories: async () => { check(); return categories.map(categoryView).sort((a,b) => a.name.localeCompare(b.name)); },
    balance: async id => ({ account_id: id, currency: "COP", balance: decimal(balance(id)) }),
    createAccount: async input => {
      check(); ensureCapacity(accounts);
      if (!["cash", "bank", "wallet"].includes(input.type) || input.currency !== "COP" || !validDate(input.opening_date)) throw new Error("Datos de cuenta inválidos.");
      const account: Account = { ...input, name: nameValue(input.name, 120), opening_balance: moneyInput(input.opening_balance), id: crypto.randomUUID(), active: true, revision: 1 };
      accounts.push(account); return { ...account };
    },
    createCategory: async input => {
      check(); ensureCapacity(categories);
      if (input.type !== "income" && input.type !== "expense") throw new Error("Tipo de categoría inválido.");
      const parentId = input.parent_id ?? null;
      if (parentId) {
        const parent = find(categories,parentId);
        if (parent.parent_id || parent.type !== input.type || !effective(parent)) throw new Error("Categoría principal no disponible.");
      }
      const name = nameValue(input.name, 100); categoryName(name, input.type,parentId);
      const category: Category = { name, type: input.type, id: crypto.randomUUID(), active: true, revision: 1,
        parent_id:parentId, fixed:false, template_code:null, display_order:null };
      categories.push(category); return categoryView(category);
    },
    updateCatalog: async (kind, id, revision, change) => {
      const item = kind === "accounts" ? find(accounts, id) : find(categories, id);
      const category = kind === "categories" ? item as Category : undefined;
      if (item.revision !== revision || (!item.active && !category?.fixed)) throw new Error("El registro cambió o está archivado.");
      if ("name" in change) {
        if (category?.fixed) throw new Error("Las categorías predefinidas no se pueden renombrar.");
        const name = nameValue(change.name, kind === "accounts" ? 120 : 100);
        if (category && name !== item.name) categoryName(name, category.type, category.parent_id ?? null, id);
        if (name !== item.name) { item.name = name; item.revision++; }
      } else {
        if (change.active && !category?.fixed) throw new Error("No admite reactivación.");
        if (item.active !== change.active) { item.active = change.active; item.revision++; }
      }
      return category ? categoryView(category) : { ...item };
    },
    movementTemplates: async () => { check(); return templates.map(templateView).sort((a,b)=>a.name.localeCompare(b.name)); },
    createTemplate: async input => {
      check(); ensureCapacity(templates);
      const t: MovementTemplate = { ...validatedTemplate(input), id:crypto.randomUUID(), active:true, revision:1, available:true };
      templates.push(t); return templateView(t);
    },
    updateTemplate: async (id,revision,change) => {
      const t=find(templates,id);
      if (!t.active || t.revision!==revision) throw new Error("La plantilla cambio o esta archivada.");
      if ("active" in change) { t.active=false; t.revision++; }
      else {
        const next=validatedTemplate({...t,...change},id);
        if (Object.entries(next).some(([k,v])=>t[k as keyof TemplateInput]!==v)) { Object.assign(t,next); t.revision++; }
      }
      return templateView(t);
    },
    createMovement: async (input, key) => {
      check();
      const amount = moneyInput(input.amount, true);
      const description = nameValue(input.description, 500);
      const data = { ...input, amount, description };
      const payload = JSON.stringify(data);
      const previous = operations.get(key);
      if (previous) {
        if (previous.payload !== payload) throw new Error("La clave corresponde a otro movimiento.");
        return current(previous.movement);
      }
      ensureCapacity(movements);
      const account = find(accounts, input.account_id), category = find(categories, input.category_id);
      if (!account.active || !effective(category) || category.type !== input.type || input.currency !== "COP") throw new Error("Cuenta o categoría no disponible.");
      if (!validDate(input.effective_date) || input.effective_date < account.opening_date) throw new Error("Fecha fuera del intervalo permitido.");
      if (input.type === "expense" && cents(amount) > balance(account.id)) throw new Error("Saldo insuficiente.");
      const movement: Movement = { ...data, id: crypto.randomUUID(), created_at: new Date().toISOString(), account_name: account.name, category_name: category.name };
      movements.push(movement); operations.set(key, { payload, movement }); return current(movement);
    },
    movement: async id => current(find(movements, id)),
    movements: async (filters, page) => {
      const items = filtered(filters); const n = Number(page);
      if (!Number.isSafeInteger(n) || n < 1) throw new Error("Página inválida.");
      return { count: items.length, results: items.slice((n - 1) * 25, n * 25).map(current),
        next: n * 25 < items.length ? String(n + 1) : null, previous: n > 1 ? String(n - 1) : null };
    },
    dashboard: async (filters): Promise<Dashboard> => {
      const items = filtered(filters);
      const income = sum(items.filter(m => m.type === "income").map(m => cents(m.amount)));
      const expense = sum(items.filter(m => m.type === "expense").map(m => cents(m.amount)));
      const selected = accounts.filter(a => !filters.account_id || a.id === filters.account_id);
      const dates = [...new Set(items.map(m => m.effective_date))].sort();
      const expenseCategories = categories.map(c => ({ category_id: c.id, name: c.name,
        amount: decimal(sum(items.filter(m => m.type === "expense" && m.category_id === c.id).map(m => cents(m.amount)))) }))
        .filter(c => cents(c.amount) > 0n).sort((a,b) => cents(a.amount) > cents(b.amount) ? -1 : cents(a.amount) < cents(b.amount) ? 1 : a.category_id.localeCompare(b.category_id));
      const roots = categories.filter(c => !c.parent_id).map(root => {
        const direct = sum(items.filter(m => m.category_id === root.id).map(m => cents(m.amount)));
        const children = categories.filter(c => c.parent_id === root.id).map(c => ({
          category_id:c.id,name:c.name,fixed:!!c.fixed,
          amount:decimal(sum(items.filter(m => m.category_id === c.id).map(m => cents(m.amount)))),
        })).filter(c => cents(c.amount) > 0n);
        return {category_id:root.id,name:root.name,type:root.type,fixed:!!root.fixed,direct_amount:decimal(direct),
          amount:decimal(direct+sum(children.map(c=>cents(c.amount)))),children};
      }).filter(c=>cents(c.amount)>0n);
      return { currency: "COP", balance: decimal(sum(selected.map(a => balance(a.id)))), income: decimal(income), expense: decimal(expense),
        net: decimal(income - expense), accounts: selected.map(a => ({ account_id: a.id, name: a.name, active: a.active, currency: "COP", balance: decimal(balance(a.id)) })),
        by_day: dates.map(date => ({ date, income: decimal(sum(items.filter(m => m.effective_date === date && m.type === "income").map(m => cents(m.amount)))),
          expense: decimal(sum(items.filter(m => m.effective_date === date && m.type === "expense").map(m => cents(m.amount)))) })),
        expenses_by_category: expenseCategories, category_totals_by_root:roots, recent: items.slice(0,5).map(current) };
    },
  };
  return { user, dataApi, dispose: () => { active = false; accounts.length = categories.length = movements.length = templates.length = 0; operations.clear(); } };
}
