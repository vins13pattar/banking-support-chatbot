import { Client } from "@langchain/langgraph-sdk";

export function createClient(
  apiUrl: string,
  apiKey: string | undefined,
  authScheme: string | undefined,
) {
  const bearer = authScheme?.toLowerCase() === "bearer";
  return new Client({
    apiKey: bearer ? undefined : apiKey,
    apiUrl,
    ...(bearer && apiKey
      ? {
          defaultHeaders: {
            Authorization: `Bearer ${apiKey}`,
          },
        }
      : authScheme
        ? {
            defaultHeaders: {
              "X-Auth-Scheme": authScheme,
            },
          }
        : {}),
  });
}
