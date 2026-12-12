import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { isAppNavigation, mayPrecache, publicType } from "../src/services/cachePolicy.ts";

const origin = "http://localhost:4173";
const request = (path, method = "GET", mode = "navigate") => ({ url: origin + path, method, mode });

test("la lista de recursos públicos no admite API, mapas, parámetros ni otro origen", () => {
  assert.equal(publicType(new URL(origin + "/offline.html"), origin), "text/html");
  for (const url of [origin + "/api/v1/users/me/", origin + "/offline.html?personal=1",
    origin + "/assets/app.js.map", "http://elsewhere.invalid/offline.html"]) {
    assert.equal(publicType(new URL(url), origin), undefined);
  }
});

test("solo las navegaciones conocidas admiten la reserva pública", () => {
  assert.equal(isAppNavigation(request("/dashboard"), origin), true);
  for (const input of [request("/api/v1/transactions/"), request("/login", "POST"), request("/perfil?name=A"),
    request("/unknown"), request("/dashboard", "GET", "cors")]) {
    assert.equal(isAppNavigation(input, origin), false);
  }
});

test("rechaza respuestas privadas, parciales, redirigidas o de tipo erróneo", () => {
  const response = (headers, extra) => ({ url: origin + "/offline.html", status: 200, redirected: false, headers: new Headers(headers), ...extra });
  assert.equal(mayPrecache(response({ "Content-Type": "text/html; charset=UTF-8" }), origin), true);
  for (const input of [response({ "Content-Type": "application/json" }),
    response({ "Content-Type": "text/html", "Cache-Control": "private, no-store" }),
    response({ "Content-Type": "text/html", Vary: "Cookie" }),
    response({ "Content-Type": "text/html" }, { status: 206 }),
    response({ "Content-Type": "text/html" }, { redirected: true })]) {
    assert.equal(mayPrecache(input, origin), false);
  }
});

test("la reserva pública carece de scripts y los iconos coinciden con el manifest", () => {
  const offline = readFileSync(new URL("../public/offline.html", import.meta.url), "utf8");
  assert.doesNotMatch(offline, /<script|\/api\/|localStorage/i);
  for (const [name, size] of [["myfinnce-192", 192], ["myfinnce-512", 512], ["myfinnce-maskable-512", 512]]) {
    const png = readFileSync(new URL("../public/icons/" + name + ".png", import.meta.url));
    assert.equal(png.readUInt32BE(16), size);
    assert.equal(png.readUInt32BE(20), size);
  }
});
