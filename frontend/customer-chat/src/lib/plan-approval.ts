export interface PlanApprovalStep {
  step_id: string;
  title: string;
  tool_name: string;
  risk_level: string;
  required_permissions: string[];
  exact_side_effect: Record<string, unknown>;
  expected_result: string;
}

export interface PlanApprovalPayload {
  type: "plan_approval";
  actor_role: "customer" | "admin";
  plan_id: string;
  plan_revision: number;
  goal: string;
  risk_level: string;
  expires_at: string;
  approval_token: string;
  steps: PlanApprovalStep[];
}

export function isPlanApprovalPayload(
  value: unknown,
): value is PlanApprovalPayload {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<PlanApprovalPayload>;
  return (
    candidate.type === "plan_approval" &&
    (candidate.actor_role === "customer" || candidate.actor_role === "admin") &&
    typeof candidate.plan_id === "string" &&
    typeof candidate.plan_revision === "number" &&
    typeof candidate.approval_token === "string" &&
    Array.isArray(candidate.steps)
  );
}
