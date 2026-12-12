export type Money = string;
export type MovementType = "income" | "expense";
export type AccountType = "cash" | "bank" | "wallet";
export type User = { id: string; name: string; email: string };
export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };
export type CatalogItem = { id: string; name: string; active: boolean; revision: number };
export type Account = CatalogItem & { type: AccountType; currency: "COP"; opening_balance: Money; opening_date: string };
export type Category = CatalogItem & { type: MovementType };
export type Balance = { account_id: string; currency: "COP"; balance: Money };
export type AccountSummary = Balance & { name: string; active: boolean };
export type MovementInput = {
  account_id: string; category_id: string; type: MovementType; amount: Money;
  currency: "COP"; effective_date: string; description: string;
};
export type Movement = MovementInput & { id: string; created_at: string; category_name: string; account_name: string };
export type MovementFilters = Partial<Record<"account_id" | "category_id" | "type" | "from" | "to", string>>;
export type Day = { date: string; income: Money; expense: Money };
export type CategoryExpense = { category_id: string; name: string; amount: Money };
export type Dashboard = {
  currency: "COP"; balance: Money; income: Money; expense: Money; net: Money;
  accounts: AccountSummary[]; by_day: Day[]; expenses_by_category: CategoryExpense[]; recent: Movement[];
};
