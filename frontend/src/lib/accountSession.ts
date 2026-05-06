const STORAGE_KEY = "voxdubbing.account_key";
const SESSION_EVENT = "voxdubbing-account-session-changed";

export function getStoredAccountKey(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem(STORAGE_KEY) ?? "";
}

export function setStoredAccountKey(accountKey: string) {
  if (typeof window === "undefined") return;
  const normalized = accountKey.trim();
  if (normalized) {
    window.localStorage.setItem(STORAGE_KEY, normalized);
  } else {
    window.localStorage.removeItem(STORAGE_KEY);
  }
  window.dispatchEvent(new Event(SESSION_EVENT));
}

export function clearStoredAccountKey() {
  setStoredAccountKey("");
}

export function onStoredAccountKeyChange(listener: () => void) {
  if (typeof window === "undefined") {
    return () => undefined;
  }
  const handler = () => listener();
  window.addEventListener("storage", handler);
  window.addEventListener(SESSION_EVENT, handler);
  return () => {
    window.removeEventListener("storage", handler);
    window.removeEventListener(SESSION_EVENT, handler);
  };
}
