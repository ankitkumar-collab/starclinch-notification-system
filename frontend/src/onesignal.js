const SDK_URL = "https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.page.js";
let initialization;

export function oneSignalConfigured() {
  const appId = import.meta.env.VITE_ONESIGNAL_APP_ID?.trim();
  return Boolean(appId && !appId.startsWith("replace-with-"));
}

export function getOneSignal() {
  if (!oneSignalConfigured()) return Promise.reject(new Error("Browser Web Push is not configured."));
  if (!initialization) {
    initialization = new Promise((resolve, reject) => {
      window.OneSignalDeferred = window.OneSignalDeferred || [];
      let settled = false;
      const script = document.createElement("script");
      script.src = SDK_URL;
      script.defer = true;
      script.onerror = () => {
        if (!settled) reject(new Error("The OneSignal browser SDK could not be loaded."));
      };
      window.OneSignalDeferred.push(async (OneSignal) => {
        try {
          await OneSignal.init({
            appId: import.meta.env.VITE_ONESIGNAL_APP_ID.trim(),
            allowLocalhostAsSecureOrigin: ["localhost", "127.0.0.1"].includes(window.location.hostname),
          });
          settled = true;
          resolve(OneSignal);
        } catch {
          reject(new Error("OneSignal could not initialize. Check the app ID and allowed site origin."));
        }
      });
      if (!document.querySelector(`script[src="${SDK_URL}"]`)) document.head.appendChild(script);
    }).catch((error) => {
      initialization = null;
      throw error;
    });
  }
  return initialization;
}

export async function waitForSubscriptionId(oneSignal, timeoutMs = 8000) {
  const currentId = oneSignal.User.PushSubscription.id;
  if (currentId) return currentId;
  return new Promise((resolve, reject) => {
    const subscription = oneSignal.User.PushSubscription;
    const timer = window.setTimeout(() => {
      subscription.removeEventListener("change", onChange);
      reject(new Error("The browser did not create a push subscription. Check notification permission and try again."));
    }, timeoutMs);
    function onChange(event) {
      const id = event.current?.id || subscription.id;
      if (id) {
        window.clearTimeout(timer);
        subscription.removeEventListener("change", onChange);
        resolve(id);
      }
    }
    subscription.addEventListener("change", onChange);
  });
}
