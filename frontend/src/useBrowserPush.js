import { useEffect, useState } from "react";
import { csrfHeaders, request } from "./api.js";
import { getOneSignal, oneSignalConfigured, waitForSubscriptionId } from "./onesignal.js";

export function useBrowserPush(user) {
  const [status, setStatus] = useState("unknown");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user || !oneSignalConfigured()) {
      setStatus("not configured");
      return undefined;
    }
    let active = true;
    let oneSignal;
    const persistSubscription = async (id, optedIn) => {
      if (!id) return;
      try {
        await request("/api/push/subscriptions/", {
          method: optedIn ? "POST" : "DELETE",
          headers: csrfHeaders(),
          body: JSON.stringify({ subscription_id: id }),
        });
        if (active) setStatus(optedIn ? "enabled" : "disabled");
      } catch (syncError) {
        if (active && syncError.code !== "subscription_not_found") {
          setError("Could not sync this browser subscription with your account.");
        }
      }
    };
    const onChange = (event) => {
      const subscription = oneSignal?.User.PushSubscription;
      const id = event.current?.id || subscription?.id;
      const optedIn = event.current?.optedIn ?? subscription?.optedIn;
      if (id && optedIn !== undefined) void persistSubscription(id, Boolean(optedIn));
    };

    getOneSignal().then(async (sdk) => {
      if (!active) return;
      oneSignal = sdk;
      await sdk.login(String(user.id));
      const subscription = sdk.User.PushSubscription;
      if (subscription.id && subscription.optedIn) await persistSubscription(subscription.id, true);
      else setStatus(subscription.optedIn ? "pending" : "disabled");
      subscription.addEventListener("change", onChange);
    }).catch(() => {
      if (active) setError("OneSignal could not initialize. Check the configured app ID and site origin.");
    });
    return () => {
      active = false;
      oneSignal?.User.PushSubscription.removeEventListener("change", onChange);
    };
  }, [user]);

  async function enable() {
    setBusy(true);
    setError("");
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
      await request("/api/push/subscriptions/", {
        method: "POST",
        headers: csrfHeaders(),
        body: JSON.stringify({ subscription_id: subscriptionId }),
      });
      setStatus("enabled");
    } catch (pushError) {
      setError(pushError.message || "Browser push could not be enabled.");
    } finally {
      setBusy(false);
    }
  }

  async function disable() {
    setBusy(true);
    setError("");
    try {
      const sdk = await getOneSignal();
      const subscriptionId = sdk.User.PushSubscription.id;
      if (subscriptionId) {
        await request("/api/push/subscriptions/", {
          method: "DELETE",
          headers: csrfHeaders(),
          body: JSON.stringify({ subscription_id: subscriptionId }),
        }).catch((requestError) => {
          if (requestError.code !== "subscription_not_found") throw requestError;
        });
      }
      await sdk.User.PushSubscription.optOut();
      setStatus("disabled");
    } catch (pushError) {
      setError(pushError.message || "Browser push could not be disabled.");
    } finally {
      setBusy(false);
    }
  }

  return { status, busy, error, enable, disable, configured: oneSignalConfigured() };
}
