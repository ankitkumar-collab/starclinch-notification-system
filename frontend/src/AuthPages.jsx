import { useState } from "react";
import { errorMessage } from "./api.js";

function CredentialForm({ title, subtitle, buttonLabel, busyLabel, onSubmit, error, busy }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  return (
    <form
      className="credential-form"
      onSubmit={async (event) => {
        event.preventDefault();
        await onSubmit({ username, password });
        setPassword("");
      }}
    >
      <div className="auth-form-heading">
        <p className="eyebrow">{subtitle}</p>
        <h1>{title}</h1>
      </div>
      <label className="field-label">
        Username
        <input autoComplete="username" name="username" value={username} onChange={(event) => setUsername(event.target.value)} required />
      </label>
      <label className="field-label">
        Password
        <input autoComplete="current-password" name="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} required />
      </label>
      {error && <p className="notice notice-error" role="alert">{errorMessage(error)}</p>}
      <button type="submit" className="button button-primary button-wide" disabled={busy}>
        {busy ? busyLabel : buttonLabel}
      </button>
    </form>
  );
}

export function AdminLoginPage({ onLogin, onLogout, navigate, initialError = "" }) {
  const [error, setError] = useState(initialError ? new Error(initialError) : null);
  const [busy, setBusy] = useState(false);

  async function submit(credentials) {
    setBusy(true);
    setError(null);
    try {
      const user = await onLogin(credentials);
      if (!user.is_staff) {
        await onLogout();
        setError(new Error("This account does not have administrator access."));
        return;
      }
      navigate("/admin/notifications");
    } catch (loginError) {
      setError(loginError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-layout">
      <section className="auth-art admin-art">
        <span className="art-orb orb-one" /><span className="art-orb orb-two" />
        <div className="auth-art-content">
          <span className="brand-mark brand-mark-large">S</span>
          <p className="eyebrow">StarClinch / Workspace</p>
          <h2>One place to orchestrate every notification.</h2>
          <p>Shape trigger-based communication across WhatsApp, email, and browser push.</p>
          <div className="art-channel-list"><span>WhatsApp</span><span>Email</span><span>Web Push</span></div>
        </div>
      </section>
      <section className="auth-main">
        <div className="auth-top-link"><span>Need the demo site?</span><button type="button" className="text-link" onClick={() => navigate("/demo")}>Open demo user page ↗</button></div>
        <div className="auth-card">
          <CredentialForm
            title="Admin sign in"
            subtitle="Secure administrator access"
            buttonLabel="Sign in to dashboard"
            busyLabel="Signing in…"
            onSubmit={submit}
            error={error}
            busy={busy}
          />
          <p className="auth-footnote">Use a Django staff account. Your session is protected with HttpOnly cookies and CSRF validation.</p>
        </div>
      </section>
    </div>
  );
}

export function DemoLoginForm({ onLogin }) {
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  async function submit(credentials) {
    setBusy(true);
    setError(null);
    try {
      await onLogin(credentials);
    } catch (loginError) {
      setError(loginError);
    } finally {
      setBusy(false);
    }
  }
  return (
    <CredentialForm
      title="Welcome back"
      subtitle="Demo website account"
      buttonLabel="Log in"
      busyLabel="Signing in…"
      onSubmit={submit}
      error={error}
      busy={busy}
    />
  );
}
