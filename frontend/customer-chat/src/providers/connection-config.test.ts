import { describe, expect, it } from "vitest";

import { resolveConnectionConfig } from "./connection-config";

describe("resolveConnectionConfig", () => {
  it("ignores attacker query destinations in deployment bearer mode", () => {
    expect(
      resolveConnectionConfig({
        envApiUrl: "/api",
        envAssistantId: "banking_support",
        envAuthScheme: "bearer",
        queryApiUrl: "https://attacker.example",
        queryAssistantId: "attacker-graph",
        queryAuthScheme: "bearer",
      }),
    ).toEqual({
      apiUrl: "/api",
      assistantId: "banking_support",
      authScheme: "bearer",
      lockedToDeployment: true,
    });
  });

  it("preserves credential-free development overrides", () => {
    expect(
      resolveConnectionConfig({
        envApiUrl: "http://localhost:2024",
        envAssistantId: "agent",
        queryApiUrl: "http://localhost:3030",
        queryAssistantId: "dev-agent",
      }),
    ).toMatchObject({
      apiUrl: "http://localhost:3030",
      assistantId: "dev-agent",
      authScheme: "",
      lockedToDeployment: false,
    });
  });
});
