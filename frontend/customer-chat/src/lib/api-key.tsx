export function getApiKey(): string | null {
  try {
    if (typeof window === "undefined") return null;
    // Development adapter only. Production OIDC should provide an in-memory
    // access token and refresh it before expiry; never persist it to localStorage.
    return window.sessionStorage.getItem("banking:oidcAccessToken") ?? null;
  } catch {
    // no-op
  }

  return null;
}
