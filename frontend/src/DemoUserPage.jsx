import { DemoLoginForm } from "./AuthPages.jsx";

export default function DemoUserPage({ user, onLogin, onLogout, browserPush }) {
  return (
    <section className="demo-page">
      <div className="page-heading demo-heading">
        <div>
          <p className="eyebrow">Demo website / Account</p>
          <h1>Website login flow</h1>
          <p className="lead">Sign in or out to fire the matching notification trigger.</p>
        </div>
        <span className="event-chip"><span className="pulse-dot" /> Login &amp; Logout events</span>
      </div>

      {!user ? (
        <div className="demo-grid">
          <div className="demo-intro-card">
            <div className="demo-icon">↗</div>
            <p className="eyebrow">Website session</p>
            <h2>Try a notification event</h2>
            <p>A successful login dispatches the Login trigger. Signing out dispatches Logout. Each configured channel is recorded separately.</p>
            <div className="demo-flow"><span>Authenticate</span><i>→</i><span>Fire trigger</span><i>→</i><span>Attempt channels</span></div>
          </div>
          <div className="demo-login-card"><DemoLoginForm onLogin={onLogin} /></div>
        </div>
      ) : (
        <div className="signed-in-grid">
          <div className="signed-in-card">
            <div className="profile-avatar">{(user.first_name || user.username || "U").slice(0, 1).toUpperCase()}</div>
            <p className="eyebrow">Authenticated session</p>
            <h2>Hello, {user.first_name || user.username}</h2>
            <p className="muted">Signed in as <strong>{user.username}</strong>{user.is_staff ? " · Administrator" : ""}</p>
            <p className="session-note">The Login trigger fired when this session was established. Log out to fire its matching event.</p>
            <button type="button" className="button button-secondary" onClick={onLogout}>Log out and fire event</button>
          </div>
          <div className="push-card">
            <div className="card-title-row"><div><p className="eyebrow">Browser channel</p><h3>Web Push subscription</h3></div><span className={`pill ${browserPush.status === "enabled" ? "pill-enabled" : "pill-muted"}`}>{browserPush.status}</span></div>
            {!browserPush.configured ? (
              <p className="muted">Not configured. Set <code>VITE_ONESIGNAL_APP_ID</code> and configure the website origin in OneSignal.</p>
            ) : (
              <>
                <p className="muted">This browser subscription is associated with your signed-in account. Push permission is requested only when you choose to enable it.</p>
                {browserPush.status === "enabled" ? (
                  <button type="button" className="button button-secondary" disabled={browserPush.busy} onClick={browserPush.disable}>{browserPush.busy ? "Updating…" : "Disable browser notifications"}</button>
                ) : (
                  <button type="button" className="button button-primary" disabled={browserPush.busy} onClick={browserPush.enable}>{browserPush.busy ? "Updating…" : "Enable browser notifications"}</button>
                )}
                {browserPush.error && <p className="notice notice-error" role="alert">{browserPush.error}</p>}
              </>
            )}
          </div>
        </div>
      )}
      <p className="footnote">A notification may be skipped when a trigger or enabled template is missing. Provider acceptance does not confirm delivery.</p>
    </section>
  );
}
