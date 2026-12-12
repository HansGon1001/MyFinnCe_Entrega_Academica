import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { ErrorMessage, Field, ResourceView, readForm, value } from "./components/ui.tsx";
import { CatalogPage } from "./features/CatalogPage.tsx";
import { DashboardPage } from "./features/DashboardPage.tsx";
import { MovementForm, MovementsPage } from "./features/MovementsPage.tsx";
import { api } from "./services/api.ts";
import { useSession } from "./services/session.tsx";
import { applyWorker, watchWorker } from "./services/updates.ts";
import { useResource } from "./services/useResource.ts";
import type { User } from "./types.ts";

const navigation = [
  { path: "/dashboard", label: "Resumen", icon: "◫" },
  { path: "/movimientos", label: "Historial", icon: "↕" },
  { path: "/cuentas", label: "Cuentas", icon: "▱" },
  { path: "/categorias", label: "Categorías", icon: "◇" },
  { path: "/perfil", label: "Perfil", icon: "○" },
];

function Brand() {
  return <div className="brand"><img src="/icons/myfinnce-192.png" alt="" width="36" height="36" /><strong>MyFinnCe</strong></div>;
}

function LoginPage() {
  const session = useSession();
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    const data = readForm(event);
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError(null);
    const form = event.currentTarget;
    try {
      await session.login(value(data, "email"), value(data, "password"));
      form.reset();
    }
    catch (reason) { setError(reason); }
    finally { submitting.current = false; setBusy(false); }
  }

  return <main className="login-page">
    <div className="login-card surface"><Brand />
      <h1>Inicia sesión</h1>
      <form onSubmit={submit}>
        {error !== null && <ErrorMessage error={error} />}
        <fieldset disabled={busy} className="stack">
          <Field label="Correo electrónico"><input className="form-control" name="email" type="email" autoComplete="username" maxLength={254} required /></Field>
          <Field label="Contraseña"><input className="form-control" name="password" type="password" autoComplete="current-password" required /></Field>
          <button className="btn btn-primary">{busy ? "Ingresando…" : "Ingresar"}</button>
        </fieldset>
      </form>
    </div>
  </main>;
}

function PrivateApp({ user }: { user: User }) {
  const session = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const main = useRef<HTMLElement>(null);
  const catalog = useResource(async (signal) => {
    const [accounts, categories] = await Promise.all([api.accounts(signal), api.categories(signal)]);
    return { accounts, categories };
  }, [], true);
  const [historyTarget, setHistoryTarget] = useState<{ account?: string; detail?: string }>({});

  useEffect(() => { main.current?.focus(); }, [location.pathname]);

  function openHistory(target: typeof historyTarget) {
    setHistoryTarget(target);
    navigate("/movimientos");
  }

  return <div className="app-shell" data-private="">
    <a className="skip-link" href="#content">Ir al contenido</a>
    <aside className="sidebar">
      <Link to="/dashboard" className="sidebar-brand" aria-label="MyFinnCe, resumen"><Brand /></Link>
      <nav aria-label="Navegación principal">
        {navigation.map((item) => <NavLink end={item.path !== "/movimientos"} key={item.path} to={item.path}
          onClick={() => setHistoryTarget({})}>
          <span aria-hidden="true" className="nav-icon">{item.icon}</span><span>{item.label}</span>
        </NavLink>)}
      </nav>
      <div className="sidebar-footer"><strong>{user.name}</strong><button className="text-action" onClick={() => void session.logout()}>Cerrar sesión</button></div>
    </aside>
    <main className="app-main" id="content" ref={main} tabIndex={-1}>
      <Routes>
        <Route path="/perfil" element={<>
          <header className="page-title"><div><h1>Perfil</h1><p>Consulta la identidad de tu sesión.</p></div></header>
          <section className="surface profile-card"><h2>Cuenta de acceso</h2>
            <dl className="profile-data"><dt>Nombre</dt><dd>{user.name}</dd><dt>Correo</dt><dd>{user.email}</dd></dl>
            <button className="btn btn-outline-primary" onClick={() => void session.logout()}>Cerrar sesión</button>
          </section>
        </>} />
        <Route path="*" element={<ResourceView resource={catalog}>{({ accounts, categories }) =>
          <Routes>
            <Route path="/dashboard" element={<DashboardPage user={user} accounts={accounts} categories={categories}
              onDetail={(detail) => openHistory({ detail })} />} />
            <Route path="/cuentas" element={<CatalogPage key="accounts" kind="accounts" items={accounts} onChange={catalog.reload}
              onHistory={(account) => openHistory({ account })} />} />
            <Route path="/categorias" element={<CatalogPage key="categories" kind="categories" items={categories} onChange={catalog.reload}
              onHistory={(account) => openHistory({ account })} />} />
            <Route path="/movimientos" element={<MovementsPage key={location.key} accounts={accounts} categories={categories}
              initialAccount={historyTarget.account} initialDetail={historyTarget.detail} />} />
            <Route path="/movimientos/nuevo" element={<MovementForm accounts={accounts} categories={categories} />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        }</ResourceView>} />
      </Routes>
    </main>
  </div>;
}

export function App() {
  const { state, validate, logout, logoutPending, uncertain } = useSession();
  const [worker, setWorker] = useState<ServiceWorker | null>(null);
  const [dismissed, setDismissed] = useState(false);
  const [updateMessage, setUpdateMessage] = useState("");
  const [updating, setUpdating] = useState(false);
  useEffect(() => watchWorker((waiting) => { setWorker(waiting); setDismissed(false); }), []);
  const location = useLocation();

  async function update() {
    if (!worker || updating || uncertain) return;
    setUpdating(true);
    try {
      if (!await applyWorker(worker)) setUpdateMessage("Cierra las operaciones abiertas antes de actualizar. Si el aviso continúa, cierra y vuelve a abrir todas las ventanas de MyFinnCe.");
    } catch {
      setUpdateMessage("La actualización no se activó. Puedes volver a intentarlo.");
    } finally {
      setUpdating(false);
    }
  }

  return <>
    {worker && !dismissed && <section className="update-bar" aria-label="Actualización disponible">
      <span role="status">{updateMessage || (uncertain ? "Concilia el movimiento pendiente antes de actualizar." : "Hay una actualización de MyFinnCe disponible.")}</span>
      <button className="btn btn-sm btn-primary" disabled={uncertain || updating} onClick={() => void update()}>{updating ? "Actualizando…" : "Actualizar"}</button>
      <button className="btn btn-sm btn-light" onClick={() => setDismissed(true)}>Más tarde</button>
    </section>}
    {(state.kind === "ready" || state.kind === "covered") &&
      <div hidden={state.kind === "covered"} inert={state.kind === "covered"} style={state.kind === "covered" ? { display: "none" } : undefined}>
        <PrivateApp key={state.user.id} user={state.user} />
      </div>}
    {(state.kind === "signedOut" || state.kind === "loginCovered") && location.pathname === "/login" &&
      <div hidden={state.kind === "loginCovered"} inert={state.kind === "loginCovered"} style={state.kind === "loginCovered" ? { display: "none" } : undefined}>
        <LoginPage />
      </div>}
    {state.kind === "ready" ? null :
      state.kind === "signedOut" ? location.pathname === "/login" ? null : <Navigate to="/login" replace /> :
      <main className="login-page">
        <div className="surface login-card"><Brand />
          <h1>{state.kind === "checking" || state.kind === "covered" || state.kind === "loginCovered" ? "Verificando conexión" : "Conexión requerida"}</h1>
          <p role="status">{logoutPending ? "Completa el cierre de sesión cuando recuperes la conexión." :
            state.kind === "blocked" ? "Vuelve a conectarte para consultar tus datos." : "Estamos comprobando tu sesión."}</p>
          {state.kind === "blocked" && <div className="form-actions">
            <button className="btn btn-primary" onClick={() => void validate()}>Reintentar</button>
            {!logoutPending && <button className="btn btn-light" onClick={() => void logout()}>Cerrar sesión</button>}
          </div>}
        </div>
      </main>}
  </>;

}
