import { randomUUID } from "node:crypto";
import { expect, request, test } from "@playwright/test";

// APIRequestContext conserva las cookies Secure por HTTP en localhost.
// El origen sigue limitado al proxy de loopback del entorno TEST.
test.use({ baseURL: "http://localhost:4173" });

test("TEST autorizado serializa ocho fallos simultáneos", async ({ baseURL }, info) => {
  test.skip(process.env.MYFINNCE_E2E_AUTH_LIMIT_TEST !== "1" || info.project.name !== "Desktop Chrome",
    "Requiere TEST autorizado, aislado y con límite habilitado.");
  const email = `${randomUUID()}@example.invalid`;
  const clients = await Promise.all(Array.from({ length: 8 }, () => request.newContext({ baseURL })));
  try {
    const tokens = await Promise.all(clients.map(async (client) => {
      const response = await client.get("/api/v1/auth/csrf/");
      expect(response.status()).toBe(200);
      return (await response.json()).csrf_token as string;
    }));
    const replies = await Promise.all(clients.map((client, index) => client.post("/api/v1/auth/login/", {
      headers: { "X-CSRFToken": tokens[index] },
      data: { email, password: "ficticia-solo-prueba-de-limite" },
    })));
    expect(replies.map((response) => response.status()).sort()).toEqual([401, 401, 401, 401, 429, 429, 429, 429]);
    for (const response of replies.filter((item) => item.status() === 429)) {
      const remaining = Number(response.headers()["retry-after"]);
      expect(remaining).toBeGreaterThan(0);
      expect(remaining).toBeLessThanOrEqual(300);
      expect((await response.json()).error.code).toBe("throttled");
    }
  } finally {
    await Promise.all(clients.map((client) => client.dispose()));
  }
});
