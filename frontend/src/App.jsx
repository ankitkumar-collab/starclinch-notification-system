import { useEffect, useState } from "react";
import { getOneSignal, oneSignalConfigured, waitForSubscriptionId } from "./onesignal.js";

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

async function updatePushSubscription(method, subscriptionId) {
  await request("/api/push/subscriptions/", {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": readCookie("csrftoken"),
    },
    body: JSON.stringify({ subscription_id: subscriptionId }),
  });
}

export default function App() {
  const [user, setUser] = useState(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pushStatus, setPushStatus] = useState("unknown");
  const [pushBusy, setPushBusy] = useState(false);
  const [pushError, setPushError] = useState("");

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

  useEffect(() => {
    if (!user || !oneSignalConfigured()) return undefined;
    let active = true;
    let oneSignal;
    const syncSubscription = async (id, optedIn) => {
      if (!id) return;
      try {
        if (optedIn) {
          await updatePushSubscription("POST", id);
          if (active) setPushStatus("enabled");
        } else {
          await updatePushSubscription("DELETE", id).catch(() => {});
          if (active) setPushStatus("disabled");
        }
      } catch {
        if (active) setPushError("Could not save this browser subscription to your account.");
      }
    };
    getOneSignal().then(async (sdk) => {
      if (!active) return;
      oneSignal = sdk;
      await sdk.login(String(user.id));
      const push = sdk.User.PushSubscription;
      if (push.id && push.optedIn) await syncSubscription(push.id, true);
      else if (active) setPushStatus(push.optedIn ? "pending" : "disabled");
      push.addEventListener("change", onSubscriptionChange);
    }).catch(() => {
      if (active) setPushError("OneSignal could not initialize. Check the configured site origin and app ID.");
    });
    async function onSubscriptionChange(event) {
      const push = oneSignal?.User.PushSubscription;
      await syncSubscription(event.current?.id || push?.id, Boolean(event.current?.optedIn ?? push?.optedIn));
    }
    return () => {
      active = false;
      oneSignal?.User.PushSubscription.removeEventListener("change", onSubscriptionChange);
    };
  }, [user]);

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
      if (oneSignalConfigured()) {
        try {
          const sdk = await getOneSignal();
          const subscriptionId = sdk.User.PushSubscription.id;
          if (subscriptionId && sdk.User.PushSubscription.optedIn) {
            await updatePushSubscription("DELETE", subscriptionId).catch(() => {});
          }
          await sdk.logout();
        } catch {
          // Django logout still works when the optional push SDK is unavailable.
        }
      }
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

  async function enableBrowserPush() {
    setPushBusy(true);
    setPushError("");
    try {
      if (!oneSignalConfigured()) throw new Error("Web Push is not configured. Set VITE_ONESIGNAL_APP_ID.");
      const sdk = await getOneSignal();
      if (!sdk.Notifications.isPushSupported()) throw new Error("This browser does not support Web Push.");
      if (Notification.permission === "denied") {
        throw new Error("Notifications are blocked for this site. Allow them in browser site settings, then try again.");
      }
      if (Notification.permission !== "granted") await sdk.Notifications.requestPermission();
      if (Notification.permission !== "granted") throw new Error("Notification permission was not granted.");
      await sdk.login(String(user.id));
      await sdk.User.PushSubscription.optIn();
      const subscriptionId = await waitForSubscriptionId(sdk);
      await updatePushSubscription("POST", subscriptionId);
      setPushStatus("enabled");
    } catch (pushRequestError) {
      setPushError(pushRequestError.message || "Browser push could not be enabled.");
    } finally {
      setPushBusy(false);
    }
  }

  async function disableBrowserPush() {
    setPushBusy(true);
    setPushError("");
    try {
      const sdk = await getOneSignal();
      const subscriptionId = sdk.User.PushSubscription.id;
      if (subscriptionId) await updatePushSubscription("DELETE", subscriptionId).catch((requestError) => {
        if (requestError.code !== "subscription_not_found") throw requestError;
      });
      await sdk.User.PushSubscription.optOut();
      setPushStatus("disabled");
    } catch (pushRequestError) {
      setPushError(pushRequestError.message || "Browser push could not be disabled.");
    } finally {
      setPushBusy(false);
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
          <div aria-labelledby="push-heading">
            <h3 id="push-heading">Browser notifications</h3>
            {!oneSignalConfigured() ? (
              <p>Not configured. Set VITE_ONESIGNAL_APP_ID to enable browser notifications.</p>
            ) : (
              <>
                <p>Subscription: {pushStatus}</p>
                {pushStatus === "enabled" ? (
                  <button type="button" onClick={disableBrowserPush} disabled={pushBusy}>Disable browser notifications</button>
                ) : (
                  <button type="button" onClick={enableBrowserPush} disabled={pushBusy}>
                    {pushBusy ? "Updating…" : "Enable browser notifications"}
                  </button>
                )}
                {pushError && <p role="alert">{pushError}</p>}
              </>
            )}
          </div>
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
