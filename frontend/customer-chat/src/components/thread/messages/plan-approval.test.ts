import { describe, expect, it } from "vitest";

import { isPlanApprovalPayload } from "../../../lib/plan-approval";

describe("isPlanApprovalPayload", () => {
  it("accepts the bounded plan approval contract", () => {
    expect(
      isPlanApprovalPayload({
        type: "plan_approval",
        actor_role: "admin",
        plan_id: "plan-1",
        plan_revision: 1,
        goal: "Block the card",
        risk_level: "high",
        expires_at: "2026-07-28T10:15:00Z",
        approval_token: "signed-approval-token",
        steps: [],
      }),
    ).toBe(true);
  });

  it("rejects an untyped generic interrupt", () => {
    expect(isPlanApprovalPayload({ approved: true })).toBe(false);
  });
});
