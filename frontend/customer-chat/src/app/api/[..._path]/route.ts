import { initApiPassthrough } from "langgraph-nextjs-api-passthrough";

// This file acts as a proxy for requests to your LangGraph server.
// Read the [Going to Production](https://github.com/langchain-ai/agent-chat-ui?tab=readme-ov-file#going-to-production) section for more information.

export const { GET, POST, PUT, PATCH, DELETE, OPTIONS, runtime } =
  initApiPassthrough({
    // The server-side route targets the authenticated BFF, never LangGraph
    // directly. The passthrough preserves the browser Authorization header;
    // the BFF verifies it and replaces it with private service identity.
    apiUrl: process.env.SUPPORT_BFF_AGENT_URL ?? "remove-me",
    apiKey: "",
    runtime: "edge",
    disableWarningLog: true,
  });
