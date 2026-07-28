"use client";

import { useMemo, useState } from "react";
import {
  CheckCircle2,
  Clock3,
  KeyRound,
  ShieldCheck,
  XCircle,
} from "lucide-react";

import { useStreamContext } from "@/providers/Stream";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { type PlanApprovalPayload } from "@/lib/plan-approval";

function readableKey(key: string) {
  return key.replaceAll("_", " ");
}

export function PlanApprovalView({
  approval,
}: {
  approval: PlanApprovalPayload;
}) {
  const stream = useStreamContext();
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [selected, setSelected] = useState(
    () => new Set(approval.steps.map((step) => step.step_id)),
  );
  const expiresAt = useMemo(
    () => new Date(approval.expires_at),
    [approval.expires_at],
  );

  const toggleStep = (stepId: string) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(stepId)) next.delete(stepId);
      else next.add(stepId);
      return next;
    });
  };

  const submitDecision = (approved: boolean) => {
    setSubmitting(true);
    try {
      stream.submit(
        {},
        {
          command: {
            resume: {
              approved,
              actor_id:
                approval.actor_role === "customer"
                  ? "demo-customer"
                  : "demo-admin",
              actor_role: approval.actor_role,
              plan_id: approval.plan_id,
              plan_revision: approval.plan_revision,
              approved_step_ids: approved ? [...selected] : [],
              edited_arguments: {},
              reviewer_comment: comment,
              expires_at: approval.expires_at,
            },
          },
        },
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section
      aria-labelledby="plan-approval-title"
      className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50 text-slate-950 shadow-sm dark:border-slate-700 dark:bg-slate-950 dark:text-slate-50"
    >
      <header className="grid gap-4 border-b border-slate-200 bg-slate-100/80 p-5 md:grid-cols-[1fr_auto] dark:border-slate-700 dark:bg-slate-900">
        <div>
          <div className="mb-2 flex items-center gap-2 text-sm font-medium text-slate-600 dark:text-slate-300">
            <ShieldCheck
              aria-hidden="true"
              className="size-4"
            />
            {approval.actor_role === "customer"
              ? "Customer consent required"
              : "Administrator approval required"}
          </div>
          <h3
            id="plan-approval-title"
            className="text-lg leading-6 font-semibold"
          >
            Review the complete action plan
          </h3>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600 dark:text-slate-300">
            {approval.goal}
          </p>
        </div>
        <div className="flex items-start gap-2 md:flex-col md:items-end">
          <span className="rounded-md bg-rose-100 px-2.5 py-1 text-xs font-semibold text-rose-800 dark:bg-rose-950 dark:text-rose-200">
            {approval.risk_level} risk
          </span>
          <span className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
            <Clock3
              aria-hidden="true"
              className="size-3.5"
            />
            Expires {expiresAt.toLocaleTimeString()}
          </span>
        </div>
      </header>

      <div className="grid gap-3 p-5">
        {approval.steps.map((step) => {
          const isSelected = selected.has(step.step_id);
          return (
            <article
              key={step.step_id}
              className={cn(
                "rounded-lg border p-4 transition-colors",
                isSelected
                  ? "border-blue-300 bg-blue-50 dark:border-blue-700 dark:bg-blue-950/40"
                  : "border-slate-200 bg-slate-100/50 dark:border-slate-700 dark:bg-slate-900/50",
              )}
            >
              <label className="flex cursor-pointer items-start gap-3">
                <input
                  type="checkbox"
                  checked={isSelected}
                  onChange={() => toggleStep(step.step_id)}
                  className="mt-1 size-4 rounded border-slate-400 accent-blue-700"
                  aria-describedby={`${step.step_id}-details`}
                />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">{step.title}</span>
                    <code className="rounded-md bg-slate-200 px-2 py-1 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                      {step.tool_name}
                    </code>
                  </span>
                  <span
                    id={`${step.step_id}-details`}
                    className="mt-1 block text-sm text-slate-600 dark:text-slate-300"
                  >
                    {step.expected_result}
                  </span>
                </span>
              </label>

              <div className="mt-4 grid gap-4 border-t border-slate-200 pt-4 lg:grid-cols-2 dark:border-slate-700">
                <div>
                  <p className="mb-2 flex items-center gap-2 text-xs font-semibold text-slate-700 dark:text-slate-200">
                    <KeyRound
                      aria-hidden="true"
                      className="size-3.5"
                    />
                    Requested permissions
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {step.required_permissions.map((permission) => (
                      <code
                        key={permission}
                        className="rounded-md border border-slate-300 bg-slate-50 px-2 py-1 text-xs dark:border-slate-600 dark:bg-slate-950"
                      >
                        {permission}
                      </code>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="mb-2 text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Exact side effect
                  </p>
                  <dl className="grid gap-1.5 text-xs">
                    {Object.entries(step.exact_side_effect).map(
                      ([key, value]) => (
                        <div
                          key={key}
                          className="grid grid-cols-[minmax(7rem,0.7fr)_1fr] gap-3"
                        >
                          <dt className="text-slate-500 capitalize dark:text-slate-400">
                            {readableKey(key)}
                          </dt>
                          <dd className="font-mono break-words text-slate-800 dark:text-slate-100">
                            {String(value)}
                          </dd>
                        </div>
                      ),
                    )}
                  </dl>
                </div>
              </div>
            </article>
          );
        })}
      </div>

      <footer className="grid gap-4 border-t border-slate-200 bg-slate-100/80 p-5 dark:border-slate-700 dark:bg-slate-900">
        <div>
          <label
            htmlFor="approval-comment"
            className="mb-2 block text-sm font-medium"
          >
            Review comment
          </label>
          <Textarea
            id="approval-comment"
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder="Add the reason for your decision"
            className="min-h-20 bg-slate-50 placeholder:text-slate-500 dark:bg-slate-950 dark:placeholder:text-slate-400"
          />
          <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
            Only selected actions are included. Unselected actions cannot run.
          </p>
        </div>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button
            type="button"
            variant="outline"
            disabled={submitting}
            onClick={() => submitDecision(false)}
            className="border-rose-300 text-rose-800 hover:bg-rose-100 dark:border-rose-800 dark:text-rose-200 dark:hover:bg-rose-950"
          >
            <XCircle
              aria-hidden="true"
              className="size-4"
            />
            Reject plan
          </Button>
          <Button
            type="button"
            disabled={submitting || selected.size === 0}
            onClick={() => submitDecision(true)}
            className="bg-blue-700 text-white hover:bg-blue-800 dark:bg-blue-500 dark:text-slate-950 dark:hover:bg-blue-400"
          >
            <CheckCircle2
              aria-hidden="true"
              className="size-4"
            />
            Approve selected
          </Button>
        </div>
      </footer>
    </section>
  );
}
