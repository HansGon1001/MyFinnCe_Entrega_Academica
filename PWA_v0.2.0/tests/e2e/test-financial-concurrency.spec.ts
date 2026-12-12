import { randomUUID } from "node:crypto";
import { expect, request, test as base, type APIRequestContext, type APIResponse } from "@playwright/test";

const testOrigin = "http://localhost:4173";
const api = "/api/v1/";
const enabled = process.env.MYFINNCE_E2E_CONCURRENCY_TEST === "1";
const test = base.extend<{ clients: [Client, Client, Client] }>({
  clients: async ({ baseURL }, use) => {
    if (baseURL !== testOrigin) throw new Error("Se requiere el proxy local de TEST.");
    const contexts: APIRequestContext[] = [];
    try {
      const first = await signIn("a", contexts);
      const second = await signIn("a", contexts);
      const other = await signIn("b", contexts);
      expect(second.owner).toBe(first.owner);
      expect(other.owner).not.toBe(first.owner);
      await use([first, second, other]);
    } finally {
      await Promise.all(contexts.map((context) => context.dispose()));
    }
  },
});

test.skip(!enabled, "Requiere TEST autorizado y la configuración dedicada de concurrencia.");

type Client = { http: APIRequestContext; csrf: string; owner: string };
type Account = { id: string; revision: number; name: string; active: boolean };
type Movement = { id: string; account_id: string; amount: string; description: string };

async function csrf(http: APIRequestContext) {
  const response = await http.get(api + "auth/csrf/");
  expect(response.status()).toBe(200);
  return (await response.json()).csrf_token as string;
}

async function signIn(titular: "a" | "b", contexts: APIRequestContext[]): Promise<Client> {
  const password = process.env[titular === "a" ? "MYFINNCE_DEMO_A_PASSWORD" : "MYFINNCE_DEMO_B_PASSWORD"];
  if (!password) throw new Error("Falta la credencial ficticia autorizada en el entorno.");
  const http = await request.newContext({ baseURL: testOrigin, maxRedirects: 0 });
  contexts.push(http);
  const reply = await http.post(api + "auth/login/", {
    headers: { "X-CSRFToken": await csrf(http) }, data: { email: `${titular}@example.invalid`, password },
  });
  expect(reply.status()).toBe(200);
  const user = await get<{ id: string; email: string }>(http, "users/me/");
  expect(user.email).toBe(`${titular}@example.invalid`);
  return { http, csrf: await csrf(http), owner: user.id };
}

async function get<T>(http: APIRequestContext, path: string): Promise<T> {
  const reply = await http.get(api + path);
  expect(reply.status()).toBe(200);
  return reply.json();
}

function write(client: Client, method: "POST" | "PATCH", path: string, data: object, key?: string) {
  const headers: Record<string, string> = { "X-CSRFToken": client.csrf };
  if (key) headers["Idempotency-Key"] = key;
  return client.http.fetch(api + path, { method, headers, data });
}

function bogotaToday() {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Bogota", year: "numeric", month: "2-digit", day: "2-digit" })
    .formatToParts(new Date());
  return ["year", "month", "day"].map((type) => parts.find((part) => part.type === type)?.value).join("-");
}

async function fixture(client: Client) {
  const tag = `concurrencia-${randomUUID()}`;
  const date = bogotaToday();
  const account = await write(client, "POST", "accounts/", {
    name: tag, type: "cash", currency: "COP", opening_balance: "100000.00", opening_date: date,
  });
  expect(account.status()).toBe(201);
  const category = await write(client, "POST", "categories/", { name: tag, type: "expense" });
  expect(category.status()).toBe(201);
  const item = await account.json() as Account;
  return { item, tag, payload: {
    account_id: item.id, category_id: (await category.json()).id as string, type: "expense", amount: "75000.00",
    currency: "COP", effective_date: date, description: tag,
  } };
}

async function saved(client: Client, id: string, balance: string, ids: string[]) {
  const total = await get<{ balance: string; currency: string }>(client.http, `accounts/${id}/balance/`);
  expect(total).toMatchObject({ balance, currency: "COP" });
  const page = await get<{ count: number; results: Movement[] }>(client.http, `transactions/?account_id=${id}`);
  expect(page.count).toBe(ids.length);
  expect(page.results.map((item) => item.id)).toEqual(ids);
}

async function conflict(reply: APIResponse, code: string) {
  expect(reply.status()).toBe(409);
  expect((await reply.json()).error.code).toBe(code);
}

test("dos gastos concurrentes no causan sobregiro", async ({ clients: [a, a2, b] }) => {
  const { item, payload } = await fixture(a);
  const replies = await Promise.all([
    write(a, "POST", "transactions/", payload, randomUUID()),
    write(a2, "POST", "transactions/", { ...payload, description: `${payload.description}-2` }, randomUUID()),
  ]);
  expect(replies.map((reply) => reply.status()).sort()).toEqual([201, 409]);
  const winner = replies.find((reply) => reply.status() === 201)!;
  await conflict(replies.find((reply) => reply.status() === 409)!, "insufficient_funds");
  await saved(a, item.id, "25000.00", [(await winner.json()).id]);
  expect((await b.http.get(`${api}accounts/${item.id}/balance/`)).status()).toBe(404);
  expect((await b.http.get(`${api}transactions/?account_id=${item.id}`)).status()).toBe(404);
});

test("dos solicitudes idénticas con la misma clave comparten el movimiento", async ({ clients: [a, a2] }) => {
  const { item, payload } = await fixture(a);
  const key = randomUUID();
  const replies = await Promise.all([
    write(a, "POST", "transactions/", payload, key),
    write(a2, "POST", "transactions/", payload, key),
  ]);
  expect(replies.map((reply) => reply.status()).sort()).toEqual([200, 201]);
  const [first, second] = await Promise.all(replies.map((reply) => reply.json() as Promise<Movement>));
  expect(second).toEqual(first);
  await saved(a, item.id, "25000.00", [first.id]);
});

test("la misma clave con payloads distintos solo confirma al ganador", async ({ clients: [a, a2] }) => {
  const first = await fixture(a);
  const second = await fixture(a);
  const key = randomUUID();
  // Dos cuentas y categorías distintas permiten llegar a la unicidad sin compartir su bloqueo de fila.
  const replies = await Promise.all([
    write(a, "POST", "transactions/", first.payload, key),
    write(a2, "POST", "transactions/", second.payload, key),
  ]);
  expect(replies.map((reply) => reply.status()).sort()).toEqual([201, 409]);
  const index = replies.findIndex((reply) => reply.status() === 201);
  const candidates = [first, second];
  const created = await replies[index].json() as Movement;
  expect(created.account_id).toBe(candidates[index].item.id);
  expect(created.description).toBe(candidates[index].tag);
  await conflict(replies[1 - index], "idempotency_conflict");
  await saved(a, candidates[index].item.id, "25000.00", [created.id]);
  await saved(a, candidates[1 - index].item.id, "100000.00", []);
});

test("una revisión de catálogo solo admite una modificación", async ({ clients: [a, a2] }) => {
  const { item, tag } = await fixture(a);
  const path = `accounts/${item.id}/`;
  const names = [`${tag}-uno`, `${tag}-dos`];
  const replies = await Promise.all([
    write(a, "PATCH", path, { revision: item.revision, name: names[0] }),
    write(a2, "PATCH", path, { revision: item.revision, name: names[1] }),
  ]);
  expect(replies.map((reply) => reply.status()).sort()).toEqual([200, 409]);
  const index = replies.findIndex((reply) => reply.status() === 200);
  await conflict(replies[1 - index], "stale_revision");
  const current = await get<Account>(a.http, path);
  expect(current).toMatchObject({ revision: item.revision + 1, name: names[index], active: true });
  // El rol HTTP es de solo inserción en auditoría. La prueba SQL comprueba el único evento confirmado.
  console.log("AUDITORIA_TEST " + JSON.stringify({ account_id: item.id, actor_id: a.owner,
    before_name: item.name, after_name: current.name, before_revision: item.revision, after_revision: current.revision }));
});

test("archivar y registrar dejan un estado coherente con el orden de confirmación", async ({ clients: [a, a2] }) => {
  const { item, payload } = await fixture(a);
  const path = `accounts/${item.id}/`;
  const [archive, movement] = await Promise.all([
    write(a, "PATCH", path, { revision: item.revision, active: false }),
    write(a2, "POST", "transactions/", payload, randomUUID()),
  ]);
  expect(archive.status()).toBe(200);
  expect(await get<Account>(a.http, path)).toMatchObject({ active: false, revision: item.revision + 1 });
  const committed = movement.status() === 201;
  if (!committed) await conflict(movement, "archived");
  const ids = committed ? [(await movement.json() as Movement).id] : [];
  await conflict(await write(a2, "POST", "transactions/", payload, randomUUID()), "archived");
  await saved(a, item.id, committed ? "25000.00" : "100000.00", ids);
});
