import type { Category, Movement, MovementType, AccountType } from "../types.ts";
import { catalogV1 } from "./catalog-v1.ts";
import { today } from "./money.ts";

export function normalizeSearch(text: string) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
}
export function matchesSearch(text: string, query: string) {
  const haystack = normalizeSearch(text);
  return normalizeSearch(query).split(/\s+/).filter(Boolean).every(token => haystack.includes(token));
}
export const eligible = (category: Category) => category.effective_active ?? category.active;
export function categoryPath(category: Category, all: Category[]) {
  const parent = all.find(c => c.id === category.parent_id);
  const label = (c: Category) => all.some(other => other.id !== c.id && other.type === c.type &&
    (other.parent_id ?? null) === (c.parent_id ?? null) && other.name.toLowerCase() === c.name.toLowerCase())
    ? c.name + (c.fixed ? " · Predefinida" : " · Personalizada") : c.name;
  return parent ? label(parent) + " > " + label(category) : label(category);
}
export function movementCategoryPath(m: Movement, categories: Category[] = []) {
  const selected = categories.find(c => c.id === m.category_id);
  return selected ? categoryPath(selected, categories) : [m.category_parent_name, m.category_name].filter(Boolean).join(" > ");
}
export function seedGuestCatalog(): Category[] {
  const byCode = new Map<string, Category>();
  return catalogV1.map(row => {
    const parent = row.parent_code ? byCode.get(row.parent_code) : undefined;
    if (row.parent_code && !parent) throw new Error("Catálogo inválido.");
    const c: Category = {id: crypto.randomUUID(), name: row.name, type: row.type as MovementType,
      active: true, revision: 1, fixed: true, effective_active: true, parent_id: parent?.id ?? null,
      parent_name: parent?.name ?? null, template_code: row.code, display_order: row.display_order};
    byCode.set(row.code, c);
    return c;
  });
}
export const accountTemplates: {code: string; name: string; type: AccountType}[] = [
  {code:"CASH01",name:"Efectivo",type:"cash"},{code:"CASH02",name:"Caja personal",type:"cash"},
  {code:"BANK01",name:"Cuenta de ahorros",type:"bank"},{code:"BANK02",name:"Cuenta corriente",type:"bank"},
  {code:"BANK03",name:"Cuenta de nómina",type:"bank"},{code:"WAL01",name:"Nequi",type:"wallet"},
  {code:"WAL02",name:"DaviPlata",type:"wallet"},{code:"WAL03",name:"Otra billetera digital",type:"wallet"},
];
export const movementTemplates = [
  {name:"Salario mensual",code:"I01.01"},{name:"Pago de arriendo",code:"E02.01"},
  {name:"Compra de combustible",code:"E04.01"},{name:"Compra de mercado",code:"E01.01"},
  {name:"Pago de internet",code:"E03.04"},{name:"Mensualidad del gimnasio",code:"E07.01"},
];
export function quickPeriod(period: string, current = today()) {
  const date = new Date(current + "T00:00:00Z");
  const iso = (d: Date) => d.toISOString().slice(0,10);
  const y = date.getUTCFullYear(), m = date.getUTCMonth();
  if (period === "today") return {from:current,to:current};
  if (period === "week") {
    const start = new Date(date); start.setUTCDate(start.getUTCDate() - (start.getUTCDay()+6)%7);
    return {from:iso(start),to:current};
  }
  if (period === "month") return {from:iso(new Date(Date.UTC(y,m,1))),to:current};
  if (period === "previous") return {from:iso(new Date(Date.UTC(y,m-1,1))),to:iso(new Date(Date.UTC(y,m,0)))};
  if (period === "year") return {from:iso(new Date(Date.UTC(y,0,1))),to:current};
  return {from:undefined,to:undefined};
}
