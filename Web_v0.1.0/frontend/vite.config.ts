import { defineConfig, type ProxyOptions } from "vite";

const apiProxy: ProxyOptions = {
  target: "http://127.0.0.1:8000",
  changeOrigin: false,
  configure(proxy) {
    proxy.on("proxyRes", (response) => {
      response.headers["cache-control"] = "no-store, private";
    });
    proxy.on("proxyReq", (_request, _original, response) => {
      if ("setHeader" in response) response.setHeader("Cache-Control", "no-store, private");
    });
  },
};

export default defineConfig({
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy: { "/api/v1/": apiProxy } },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, proxy: { "/api/v1/": apiProxy } },
});
