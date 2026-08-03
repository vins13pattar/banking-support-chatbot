export interface ConnectionConfigInput {
  envApiUrl?: string;
  envAssistantId?: string;
  envAuthScheme?: string;
  queryApiUrl?: string | null;
  queryAssistantId?: string | null;
  queryAuthScheme?: string | null;
}

export interface ResolvedConnectionConfig {
  apiUrl?: string;
  assistantId?: string;
  authScheme: string;
  lockedToDeployment: boolean;
}

export function resolveConnectionConfig(
  input: ConnectionConfigInput,
): ResolvedConnectionConfig {
  const deploymentBearer =
    input.envAuthScheme?.trim().toLowerCase() === "bearer";
  if (deploymentBearer) {
    return {
      apiUrl: input.envApiUrl,
      assistantId: input.envAssistantId,
      authScheme: "bearer",
      lockedToDeployment: true,
    };
  }
  return {
    apiUrl: input.queryApiUrl || input.envApiUrl,
    assistantId: input.queryAssistantId || input.envAssistantId,
    authScheme: input.queryAuthScheme || input.envAuthScheme || "",
    lockedToDeployment: false,
  };
}
