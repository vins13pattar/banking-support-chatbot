type BankingAuthAdapter = {
  getAccessToken: () => Promise<string>;
};

declare global {
  interface Window {
    bankingAuth?: BankingAuthAdapter;
  }
}

export async function authenticatedFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  const adapter = window.bankingAuth;
  if (!adapter) {
    throw new Error(
      'Workforce identity provider adapter is not initialized. Configure window.bankingAuth.',
    );
  }
  const token = await adapter.getAccessToken();
  if (!token) {
    throw new Error('Workforce authentication is required.');
  }
  const headers = new Headers(init.headers);
  headers.set('Authorization', `Bearer ${token}`);
  return fetch(input, {
    ...init,
    headers,
    credentials: 'omit',
  });
}
