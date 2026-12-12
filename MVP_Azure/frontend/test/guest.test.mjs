import { test } from "node:test";
import assert from "node:assert/strict";
import { createGuest } from "../src/services/guest.ts";
import { today } from "../src/services/money.ts";

test("guest exact balance, filtering, idempotency, isolation and disposal", async () => {
  const g = createGuest(), other = createGuest(), api = g.dataApi;
  const signal = new AbortController().signal;
  const account = await api.createAccount({ name: "Caja demo", type: "cash", currency: "COP", opening_balance: "0.00", opening_date: today() });
  const income = await api.createCategory({ name: "Salario", type: "income" });
  const expense = await api.createCategory({ name: "Comida", type: "expense" });
  const input = { account_id: account.id, category_id: income.id, type: "income", currency: "COP", amount: "100000.00", effective_date: today(), description: "Prueba" };
  await api.createMovement(input, "key-1");
  await api.createMovement(input, "key-1");
  await assert.rejects(api.createMovement({ ...input, amount: "1.00" }, "key-1"));
  await api.createMovement({ ...input, category_id: expense.id, type: "expense", amount: "25000.00" }, "key-2");
  await assert.rejects(api.createMovement({ ...input, category_id: expense.id, type: "expense", amount: "75000.01" }, "key-3"));
  const panel = await api.dashboard({}, signal);
  assert.equal(panel.balance, "75000.00"); assert.equal(panel.income, "100000.00"); assert.equal(panel.expense, "25000.00");
  assert.equal((await api.movements({}, "1", signal)).count, 2);
  assert.equal((await api.dashboard({ type: "expense" }, signal)).balance, "75000.00");
  assert.equal((await other.dataApi.accounts(signal)).length, 0);
  await assert.rejects(other.dataApi.balance(account.id, signal));
  await api.updateCatalog("accounts", account.id, 1, { active: false });
  await assert.rejects(api.createMovement(input, "new"));
  g.dispose();
  await assert.rejects(api.accounts(signal));
  assert.equal((await createGuest().dataApi.movements({}, "1", signal)).count, 0);
});
