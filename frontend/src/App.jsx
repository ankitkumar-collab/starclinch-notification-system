import { useEffect, useState } from "react";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

function readCookie(name) {
  const prefix = `${name}=`;
  const item = document.cookie.split(";").map((cookie) => cookie.trim()).find((cookie) => cookie.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    credentials: "include",
    ...options,
  });
  const payload = response.status === 204 ? null : await response.json();
  if (!response.ok) {
    const error = new Error(payload?.error?.message || "The request could not be completed.");
    error.code = payload?.error?.code;
    throw error;
  }
  return payload;
}

async function bootstrapCsrf() {
  await request("/api/auth/csrf/");
}

export default function App() {
  const [user, setUser] = useState(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        await bootstrapCsrf();
        const payload = await request("/api/auth/me/");
        if (active) setUser(payload.user);
      } catch (requestError) {
        // An unauthenticated session is the normal first-visit state.
        if (active && requestError.code !== "not_authenticated") setError(requestError.message);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  async function handleLogin(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await bootstrapCsrf();
      const payload = await request("/api/auth/login/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": readCookie("csrftoken"),
        },
        body: JSON.stringify({ username, password }),
      });
      setUser(payload.user);
      setPassword("");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    setBusy(true);
    setError("");
    try {
      await request("/api/auth/logout/", {
        method: "POST",
        headers: { "X-CSRFToken": readCookie("csrftoken") },
      });
      setUser(null);
      setPassword("");
      await bootstrapCsrf();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <main><p>Checking your session…</p></main>;

  return (
    <main>
      <h1>StarClinch Notification Management</h1>
      {error && <p role="alert">{error}</p>}
      {user ? (
        <section aria-labelledby="session-heading">
          <h2 id="session-heading">Welcome, {user.first_name || user.username}</h2>
          <p>Signed in as {user.username}{user.is_staff ? " · Admin" : ""}</p>
          <button type="button" onClick={handleLogout} disabled={busy}>
            {busy ? "Signing out…" : "Log out"}
          </button>
        </section>
      ) : (
        <form onSubmit={handleLogin}>
          <h2>Log in</h2>
          <label>
            Username
            <input
              autoComplete="username"
              name="username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              required
            />
          </label>
          <label>
            Password
            <input
              autoComplete="current-password"
              name="password"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>
          <button type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Log in"}
          </button>
        </form>
      )}
    </main>
  );
}
