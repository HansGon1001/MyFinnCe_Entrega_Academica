import test from "node:test";
import assert from "node:assert/strict";
import { api, ApiError, ConnectionError } from "../src/services/api.ts";

globalThis.window = { location: { origin: "http://localhost:5173" } };
const json = (body, status = 200) => Response.json(body, { status });

test("escrituras de mismo origen con CSRF fresco, sin caché y con la misma clave al reintentar", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async (url, request) => {
    assert.equal(url.origin, window.location.origin);
    assert.equal(request.credentials, "same-origin");
    assert.equal(request.cache, "no-store");
    return url.pathname.includes("csrf") ? json({ csrf_token: "test-csrf" }) : json({ id: "demo" }, 201);
  });
  const key = "a".repeat(32);
  const payload = { amount: "25000.00" };
  await api.createMovement(payload, key);
  await api.createMovement(payload, key);
  const [firstCsrf, firstWrite, secondCsrf, secondWrite] = fetch.mock.calls.map((call) => call.arguments);
  assert.equal(firstCsrf[0].pathname, "/api/v1/auth/csrf/");
  assert.equal(secondCsrf[0].pathname, firstCsrf[0].pathname);
  for (const request of [firstWrite[1], secondWrite[1]]) {
    assert.equal(request.headers.get("X-CSRFToken"), "test-csrf");
    assert.equal(request.headers.get("Idempotency-Key"), key);
    assert.equal(JSON.parse(request.body).amount, "25000.00");
  }
});

test("distingue respuestas 401, 403, 404, 409 y fallo de transporte", async (t) => {
  let status = 401;
  const mock = t.mock.method(globalThis, "fetch", async () => json({ error: { code: "demo", message: "Error" } }, status));
  for (status of [401, 403, 404, 409]) {
    await assert.rejects(api.user(), (error) => error instanceof ApiError && error.status === status);
  }
  mock.mock.mockImplementationOnce(async () => { throw new TypeError("Offline"); });
  await assert.rejects(api.user(), ConnectionError);
});

test("la paginación evita solicitudes fuera del prefijo local y el sondeo omite actividad", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async (_url, options) => {
    assert.equal(options.headers.get("X-MyFinnCe-Activity"), null);
    return json({ results: [], next: "https://otro.invalid/api/v1/accounts/" });
  });
  await assert.rejects(api.accounts(new AbortController().signal), /Ruta de API inválida/);
  assert.equal(fetch.mock.calls.length, 1);
});
