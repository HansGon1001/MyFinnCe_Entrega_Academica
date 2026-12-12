import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { ErrorMessage, Field, ResourceView, readForm, value } from "./components/ui.tsx";
import { CategoriesPage } from "./features/CategoriesPage.tsx";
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
  const [registration, setRegistration] = useState(false);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [notice, setNotice] = useState("");
  const emptyLogin = { email: "", password: "" };
  const emptyRegistration = { name: "", email: "", password: "", confirm_password: "" };
  const [loginDraft, setLoginDraft] = useState(emptyLogin);
  const [registrationDraft, setRegistrationDraft] = useState(emptyRegistration);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmation, setShowConfirmation] = useState(false);
  const submitting = useRef(false);
  const formRef = useRef<HTMLFormElement>(null);
  const draft = mode === "register" ? registrationDraft : loginDraft;

  useEffect(() => {
    const controller = new AbortController();
    api.accessOptions(controller.signal).then(options => setRegistration(options.registration === true)).catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    function clearDrafts() {
      setLoginDraft({ email: "", password: "" });
      setRegistrationDraft({ name: "", email: "", password: "", confirm_password: "" });
      setShowPassword(false);
      setShowConfirmation(false);
      setError(null);
      setNotice("");
      formRef.current?.reset();
    }
    window.addEventListener("offline", clearDrafts);
    window.addEventListener("pagehide", clearDrafts);
    return () => {
      window.removeEventListener("offline", clearDrafts);
      window.removeEventListener("pagehide", clearDrafts);
    };
  }, []);

  function changeField(name: string, next: string) {
    if (mode === "register") setRegistrationDraft(old => ({ ...old, [name]: next }));
    else setLoginDraft(old => ({ ...old, [name]: next }));
    setError(null);
  }

  function switchMode(next: "login" | "register") {
    if (next === mode) return;
    // Read live DOM values too, so browser autofill is preserved in its own draft.
    if (formRef.current) {
      const data = new FormData(formRef.current);
      if (mode === "register") setRegistrationDraft({
        name: value(data, "name"), email: value(data, "email"),
        password: value(data, "password"), confirm_password: value(data, "confirm_password"),
      });
      else setLoginDraft({ email: value(data, "email"), password: value(data, "password") });
    }
    setMode(next);
    setError(null);
    setNotice("");
    setShowPassword(false);
    setShowConfirmation(false);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    const data = readForm(event);
    if (submitting.current) return;
    if (mode === "register" && value(data, "password") !== value(data, "confirm_password")) {
      setError(new Error("Las contraseñas no coinciden."));
      return;
    }
    submitting.current = true;
    setBusy(true);
    setError(null);
    try {
      if (mode === "register") {
        await session.register(value(data, "name"), value(data, "email"), value(data, "password"), value(data, "confirm_password"));
        setRegistrationDraft(emptyRegistration);
        setLoginDraft({ email: value(data, "email"), password: "" });
        setMode("login");
        setNotice("Cuenta creada. Inicia sesión con tus credenciales.");
      } else {
        await session.login(value(data, "email"), value(data, "password"));
        setLoginDraft(emptyLogin);
        setRegistrationDraft(emptyRegistration);
      }
      setShowPassword(false);
      setShowConfirmation(false);
    }
    catch (reason) { setError(reason); }
    finally { submitting.current = false; setBusy(false); }
  }

  return <main className="login-page">
    <div className="login-card surface"><Brand />
      <h1>{mode === "register" ? "Crea tu cuenta" : "Inicia sesión"}</h1>
      {registration && <div className="form-actions mb-3" aria-label="Modo de acceso">
        <button type="button" className={mode === "login" ? "btn btn-primary" : "btn btn-light"} disabled={busy} onClick={() => switchMode("login")}>Iniciar sesión</button>
        <button type="button" className={mode === "register" ? "btn btn-primary" : "btn btn-light"} disabled={busy} onClick={() => switchMode("register")}>Registrarse</button>
      </div>}
      {notice && <p className="alert alert-success" role="status">{notice}</p>}
      <form key={mode} ref={formRef} onSubmit={submit}>
        {error !== null && <ErrorMessage error={error} />}
        <fieldset disabled={busy} className="stack">
          {mode === "register" && <Field label="Nombre completo"><input className="form-control" name="name" autoComplete="name" maxLength={150} value={registrationDraft.name} onChange={e => changeField("name", e.target.value)} required /></Field>}
          <Field label="Correo electrónico"><input className="form-control" name="email" type="email" autoComplete="username" maxLength={254} value={draft.email} onChange={e => changeField("email", e.target.value)} required /></Field>
          <div>
            <Field label="Contraseña"><input className="form-control" name="password" type={showPassword ? "text" : "password"} autoComplete={mode === "register" ? "new-password" : "current-password"} minLength={mode === "register" ? 12 : undefined} maxLength={mode === "register" ? 128 : 4096} value={draft.password} onChange={e => changeField("password", e.target.value)} required /></Field>
            <button type="button" className="btn btn-sm btn-outline-secondary mt-1" aria-pressed={showPassword} onClick={() => setShowPassword(old => !old)}>{showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}</button>
          </div>
          {mode === "register" && <>
            <div>
              <Field label="Confirmar contraseña"><input className="form-control" name="confirm_password" type={showConfirmation ? "text" : "password"} autoComplete="new-password" minLength={12} maxLength={128} value={registrationDraft.confirm_password} onChange={e => changeField("confirm_password", e.target.value)} required /></Field>
              <button type="button" className="btn btn-sm btn-outline-secondary mt-1" aria-pressed={showConfirmation} onClick={() => setShowConfirmation(old => !old)}>{showConfirmation ? "Ocultar confirmación" : "Mostrar confirmación"}</button>
            </div>
            <div className="small text-muted">
              <strong>Requisitos de contraseña</strong>
              <ul className="mb-2">
                <li>Entre 12 y 128 caracteres.</li>
                <li>No usar únicamente números ni contraseñas comunes.</li>
                <li>Evitar similitudes con tu nombre o correo electrónico.</li>
                <li>Las dos contraseñas deben coincidir.</li>
              </ul>
              <p className="mb-0">Registro académico; no se verifica la propiedad del correo ni hay recuperación de contraseña. Usa datos ficticios.</p>
            </div>
          </>}
          <button className="btn btn-primary">{busy ? "Procesando…" : mode === "register" ? "Crear cuenta" : "Ingresar"}</button>
        </fieldset>
      </form>
      <div className="border-top mt-3 pt-3 d-grid gap-2">
        <button type="button" className="btn btn-outline-primary" disabled={busy} onClick={session.enterGuest}>Continuar como invitado</button>
        <p className="small text-muted mb-0">Explora MyFinnCe con datos ficticios temporales, sin crear una cuenta.</p>
      </div>
    </div>
  </main>;
}

function PrivateApp({ user }: { user: User }) {
  const session = useSession();
  const api = session.dataApi;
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
      <div className="sidebar-footer"><strong>{user.name}</strong><button className="text-action" onClick={() => void session.logout()}>{session.guest ? "Finalizar demostración" : "Cerrar sesión"}</button></div>
    </aside>
    <main className="app-main" id="content" ref={main} tabIndex={-1}>
      {session.guest && <p className="alert alert-warning" role="status"><strong>Modo invitado.</strong> Usa datos ficticios. Se eliminan al salir, recargar o perder conexión.</p>}
      <Routes>
        <Route path="/perfil" element={<>
          <header className="page-title"><div><h1>Perfil</h1><p>Consulta la identidad de tu sesión.</p></div></header>
          <section className="surface profile-card"><h2>Cuenta de acceso</h2>
            <dl className="profile-data"><dt>Nombre</dt><dd>{user.name}</dd><dt>Correo</dt><dd>{user.email}</dd></dl>
            <button className="btn btn-outline-primary" onClick={() => void session.logout()}>{session.guest ? "Finalizar demostración" : "Cerrar sesión"}</button>
          </section>
        </>} />
        <Route path="*" element={<ResourceView resource={catalog}>{({ accounts, categories }) =>
          <Routes>
            <Route path="/dashboard" element={<DashboardPage user={user} accounts={accounts} categories={categories}
              onDetail={(detail) => openHistory({ detail })} />} />
            <Route path="/cuentas" element={<CatalogPage key="accounts" kind="accounts" items={accounts} onChange={catalog.reload}
              onHistory={(account) => openHistory({ account })} />} />
            <Route path="/categorias" element={<CategoriesPage items={categories} onChange={catalog.reload} />} />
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
