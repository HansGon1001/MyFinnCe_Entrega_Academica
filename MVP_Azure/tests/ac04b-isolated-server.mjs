import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { resolve, sep, extname } from "node:path";

// Static fixtures only. No proxy, database connection, or forwarding of API traffic.
const [variant, portText] = process.argv.slice(2);
if (!["web", "pwa"].includes(variant) || !["4187", "4188"].includes(portText)) throw new Error("Invalid isolated origin");
const root = resolve(import.meta.dirname, "../dist/ac04b-candidate-" + variant);
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".webmanifest": "application/manifest+json" };
createServer(async (req, res) => {
  try {
    const pathname = new URL(req.url, "http://127.0.0.1").pathname;
    if (pathname.startsWith("/api/") || !["GET", "HEAD"].includes(req.method)) {
      res.writeHead(503, {"Content-Type":"application/json", "Cache-Control":"no-store, private"});
      return res.end(JSON.stringify({error:{code:"isolated",message:"API simulada requerida"}}));
    }
    const file = resolve(root, "." + (extname(pathname) ? pathname : "/index.html"));
    if (!file.startsWith(root + sep)) { res.writeHead(403); return res.end(); }
    const content = await readFile(file);
    res.writeHead(200, {"Content-Type":types[extname(file)] ?? "application/octet-stream", "Cache-Control":pathname === "/service-worker.js" ? "no-cache" : "public, max-age=0"});
    res.end(req.method === "HEAD" ? undefined : content);
  } catch { res.writeHead(404); res.end(); }
}).listen(Number(portText), "127.0.0.1");
