import { defineConfig, type ProxyOptions } from "vite";
import { VitePWA, type VitePluginPWAAPI } from "vite-plugin-pwa";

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

export default defineConfig(({ mode }) => ({
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy: { "/api/v1/": apiProxy } },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, proxy: { "/api/v1/": apiProxy } },
  plugins: mode === "web" ? [] : pwaPlugins(),
}));

function pwaPlugins() {
  const plugins = VitePWA({
    strategies: "injectManifest",
    srcDir: "src",
    filename: "service-worker.ts",
    injectRegister: false,
    includeManifestIcons: false,
    injectManifest: {
      globPatterns: ["offline.html", "icons/myfinnce-192.png", "icons/myfinnce-512.png", "icons/myfinnce-maskable-512.png"],
    },
    manifest: {
      id: "/", name: "MyFinnCe", short_name: "MyFinnCe", start_url: "/", scope: "/",
      display: "standalone", lang: "es-CO", theme_color: "#6941d9", background_color: "#ffffff",
      icons: [
        { src: "/icons/myfinnce-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
        { src: "/icons/myfinnce-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
        { src: "/icons/myfinnce-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
      ],
    },
  });
  return [...plugins, {
    name: "myfinnce-public-precache",
    apply: "build" as const,
    buildStart() {
      // El plugin agrega el manifest instalado después de resolver su configuración.
      const api: VitePluginPWAAPI | undefined = plugins.find(({ name }) => name === "vite-plugin-pwa")?.api;
      if (!api) throw new Error("No se encontró la API de Vite PWA.");
      api.extendManifestEntries((entries) => entries.filter((entry) =>
        (typeof entry === "string" ? entry : entry.url) !== "manifest.webmanifest"));
    },
  }];
}
