// Development-only bridge between the stream and thread clients. A refresh
// intentionally clears the value; production OIDC owns token acquisition and
// refresh without browser storage.
let inMemoryApiKey: string | null = null;

export function getApiKey(): string | null {
  return inMemoryApiKey;
}

export function setApiKey(apiKey: string): void {
  inMemoryApiKey = apiKey || null;
}
