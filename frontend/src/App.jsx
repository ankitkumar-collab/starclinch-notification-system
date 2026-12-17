import { useCallback, useEffect, useState } from "react";
import { AdminLoginPage } from "./AuthPages.jsx";
import { bootstrapCsrf, csrfHeaders, request } from "./api.js";
import DemoUserPage from "./DemoUserPage.jsx";
import NotificationSettingsPage from "./NotificationSettingsPage.jsx";
import { getOneSignal, oneSignalConfigured } from "./onesignal.js";
import { useBrowserPush } from "./useBrowserPush.js";

function AppLink({ to, navigate, children, className = "" }) {
  return (
    <a
      href={to}
      className={className}
      onClick={(event) => {
        event.preventDefault();
        navigate(to);
      }}
    >
      {children}
    </a>
  );
}

function AppShell({ user, path, navigate, onLogout, error, children }) {
  return (
    <div className="app-frame">
      <aside className="sidebar">
        <AppLink to="/admin/notifications" navigate={navigate} className="brand-lockup">
          <span className="brand-mark">S</span>
          <span><strong>StarClinch</strong><small>Notification Studio</small></span>
        </AppLink>
        <div className="sidebar-label">Workspace</div>
        <nav className="side-nav" aria-label="Main navigation">
          {user?.is_staff && (
            <AppLink to="/admin/notifications" navigate={navigate} className={`nav-item ${path.startsWith("/admin/notifications") ? "active" : ""}`}>
              <span className="nav-icon">▦</span><span>Notification settings</span>
            </AppLink>
          )}
          <AppLink to="/demo" navigate={navigate} className={`nav-item ${path === "/demo" ? "active" : ""}`}>
            <span className="nav-icon">⌂</span><span>Demo website</span>
          </AppLink>
          {!user?.is_staff && (
            <AppLink to="/admin/login" navigate={navigate} className={`nav-item ${path === "/admin/login" ? "active" : ""}`}>
              <span className="nav-icon">⌑</span><span>Administrator sign in</span>
            </AppLink>
          )}
        </nav>
        <div className="sidebar-spacer" />
        <div className="sidebar-foot">
          <span className="online-dot" /> Backend-connected workspace
        </div>
      </aside>
      <div className="app-main-column">
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><b>/</b><strong>{path.startsWith("/admin") ? "Notification settings" : "Demo website"}</strong></div>
          <div className="topbar-user">
            <span className="topbar-avatar">{(user?.first_name || user?.username || "U").slice(0, 1).toUpperCase()}</span>
            <span className="topbar-name">{user?.first_name || user?.username || "Guest"}</span>
            {user && <button type="button" className="text-link signout-link" onClick={onLogout}>Sign out</button>}
          </div>
        </header>
        <main className="page-content">
          {error && <div className="notice notice-error page-notice" role="alert">{error}</div>}
          {children}
        </main>
      </div>
    </div>
  );
}

function AccessDenied({ navigate }) {
  return (
    <main className="center-state">
      <span className="denied-icon">!</span>
      <p className="eyebrow">Access restricted</p>
      <h1>Administrator access required</h1>
      <p>This account cannot open Notification Settings. Sign in with a Django staff account.</p>
      <button type="button" className="button button-primary" onClick={() => navigate("/admin/login")}>Return to admin sign in</button>
    </main>
  );
}

export default function App() {
  const [path, setPath] = useState(window.location.pathname || "/demo");
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState("");
  const browserPush = useBrowserPush(user);

  const navigate = useCallback((destination) => {
    if (window.location.pathname !== destination) window.history.pushState({}, "", destination);
    setPath(destination);
  }, []);

  useEffect(() => {
    const onPopState = () => setPath(window.location.pathname || "/demo");
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        await bootstrapCsrf();
        const payload = await request("/api/auth/me/");
        if (active) setUser(payload.user);
      } catch (error) {
        if (active && error.code !== "not_authenticated") setAuthError(error.message);
      } finally {
        if (active) setAuthLoading(false);
      }
    })();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (path === "/") navigate("/demo");
    else if (path === "/admin" || path === "/admin/") navigate("/admin/notifications");
  }, [path, navigate]);

  useEffect(() => {
    if (authLoading) return;
    if (path.startsWith("/admin/notifications") && !user) navigate("/admin/login");
    else if (path === "/admin/login" && user?.is_staff) navigate("/admin/notifications");
  }, [authLoading, path, user, navigate]);

  async function login(credentials) {
    await bootstrapCsrf();
    const payload = await request("/api/auth/login/", {
      method: "POST",
      headers: csrfHeaders(),
      body: JSON.stringify(credentials),
    });
    // Django rotates the CSRF secret during login; refresh the client token
    // before any follow-up authenticated writes (logout, template edits, push).
    await bootstrapCsrf();
    setAuthError("");
    setUser(payload.user);
    return payload.user;
  }

  async function logout() {
    let oneSignal;
    let subscriptionId;
    if (oneSignalConfigured()) {
      try {
        oneSignal = await getOneSignal();
        subscriptionId = oneSignal.User.PushSubscription.id;
      } catch {
        // Session logout remains available if the optional push SDK is offline.
      }
    }
    try {
      await request("/api/auth/logout/", {
        method: "POST",
        headers: csrfHeaders(),
        body: JSON.stringify(subscriptionId ? { subscription_id: subscriptionId } : {}),
      });
    } catch (error) {
      setAuthError(error.message);
      throw error;
    }
    if (oneSignal) await oneSignal.logout().catch(() => {});
    setUser(null);
    await bootstrapCsrf().catch(() => {});
  }

  if (authLoading) {
    return <main className="boot-screen"><span className="spinner" /><p>Connecting to your workspace…</p></main>;
  }

  if (path === "/admin/login") {
    return (
      <AdminLoginPage
        onLogin={login}
        onLogout={logout}
        navigate={navigate}
        initialError={authError}
      />
    );
  }

  if (path.startsWith("/admin/notifications")) {
    if (!user) return <main className="boot-screen"><span className="spinner" /><p>Redirecting to administrator sign in…</p></main>;
    if (!user.is_staff) return <AccessDenied navigate={navigate} />;
    return (
      <AppShell user={user} path={path} navigate={navigate} error={authError} onLogout={() => void logout().then(() => navigate("/admin/login")).catch(() => {})}>
        <NotificationSettingsPage />
      </AppShell>
    );
  }

  return (
    <AppShell user={user} path="/demo" navigate={navigate} error={authError} onLogout={() => void logout().catch(() => {})}>
      <DemoUserPage user={user} onLogin={login} onLogout={() => void logout().catch(() => {})} browserPush={browserPush} />
    </AppShell>
  );
}
