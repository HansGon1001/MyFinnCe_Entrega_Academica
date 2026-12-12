import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "bootstrap/dist/css/bootstrap.min.css";
import "./styles.css";
import { App } from "./App.tsx";
import { SessionProvider } from "./services/session.tsx";

createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <SessionProvider><App /></SessionProvider>
  </BrowserRouter>,
);
