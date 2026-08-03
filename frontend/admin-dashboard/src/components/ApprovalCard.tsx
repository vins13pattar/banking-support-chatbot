import React, { useState } from 'react';
import {
  Badge,
  Button,
  Field,
  Textarea,
} from '@fluentui/react-components';

interface PlanStep {
  step_id: string;
  title: string;
  tool_name: string;
  risk_level: string;
  required_permissions: string[];
  exact_side_effect: Record<string, unknown>;
  expected_result: string;
}

interface PlanApprovalContract {
  goal: string;
  plan_id: string;
  plan_revision: number;
  expires_at: string;
  steps: PlanStep[];
}

export interface ApprovalRequest {
  approval_id: string;
  thread_id: string;
  customer_id: string;
  action_type: string;
  action_summary: string;
  risk_level: 'low' | 'medium' | 'high' | 'critical';
  proposed_payload: Record<string, unknown> & {
    approval_contract?: PlanApprovalContract;
    steps?: PlanStep[];
    goal?: string;
    plan_id?: string;
    plan_revision?: number;
    expires_at?: string;
  };
  requested_at: string;
  queue_name: string;
  assigned_reviewer: string;
  is_assigned_to_current_reviewer: boolean;
}

interface Props {
  request: ApprovalRequest;
  onClaim: (threadId: string) => Promise<void>;
  onDecision: (
    threadId: string,
    approved: boolean,
    comment: string,
    reasonCode: string,
    escalationQueue?: string,
  ) => Promise<void>;
}

const ApprovalCard: React.FC<Props> = ({ request, onClaim, onDecision }) => {
  const [comment, setComment] = useState('');
  const [reasonCode, setReasonCode] = useState('');
  const [escalationQueue, setEscalationQueue] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleDecision = async (approved: boolean) => {
    setIsSubmitting(true);
    try {
      await onDecision(
        request.thread_id,
        approved,
        comment,
        reasonCode,
        reasonCode === 'specialist_review_required' ? escalationQueue : undefined,
      );
    } finally {
      setIsSubmitting(false);
    }
  };
  const handleClaim = async () => {
    setIsSubmitting(true);
    try {
      await onClaim(request.thread_id);
    } finally {
      setIsSubmitting(false);
    }
  };
  const plan =
    request.proposed_payload.approval_contract ??
    (Array.isArray(request.proposed_payload.steps)
      ? {
          goal: String(request.proposed_payload.goal ?? request.action_summary),
          plan_id: String(request.proposed_payload.plan_id ?? request.thread_id),
          plan_revision: Number(request.proposed_payload.plan_revision ?? 1),
          expires_at: String(request.proposed_payload.expires_at ?? request.requested_at),
          steps: request.proposed_payload.steps,
        }
      : null);
  const badgeColor =
    request.risk_level === 'critical' || request.risk_level === 'high'
      ? 'danger'
      : request.risk_level === 'medium'
        ? 'warning'
        : 'success';
  const approvalReason =
    reasonCode === 'customer_request_verified' || reasonCode === 'policy_exception_approved';
  const rejectionReason = Boolean(reasonCode) && !approvalReason;

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <div className="card-title">{request.action_type}</div>
          <div className="card-subtitle">{new Date(request.requested_at).toLocaleString()}</div>
        </div>
        <Badge appearance="filled" color={badgeColor} shape="rounded">
          {request.risk_level} Risk
        </Badge>
      </div>
      
      <div className="card-body">
        <div className="data-label">Summary</div>
        <div className="data-value">{request.action_summary}</div>
        
        <div className="data-label">Customer ID</div>
        <div className="data-value">{request.customer_id}</div>

        <div className="data-label">Queue owner</div>
        <div className="data-value">
          {request.assigned_reviewer || `Unassigned · ${request.queue_name}`}
        </div>
        
        {plan ? (
          <section className="plan-review" aria-label="Proposed execution plan">
            <div className="plan-review-header">
              <div>
                <div className="data-label">Plan goal</div>
                <p className="plan-goal">{plan.goal}</p>
              </div>
              <div className="plan-version">
                Revision {plan.plan_revision}
              </div>
            </div>
            <div className="plan-steps">
              {plan.steps.map((step) => (
                <article className="plan-step" key={step.step_id}>
                  <div className="plan-step-title">
                    <strong>{step.title}</strong>
                    <code>{step.tool_name}</code>
                  </div>
                  <p>{step.expected_result}</p>
                  <div className="plan-step-grid">
                    <div>
                      <span className="data-label">Permissions</span>
                      <div className="permission-list">
                        {step.required_permissions.map((permission) => (
                          <code key={permission}>{permission}</code>
                        ))}
                      </div>
                    </div>
                    <div>
                      <span className="data-label">Exact side effect</span>
                      <dl>
                        {Object.entries(step.exact_side_effect).map(([key, value]) => (
                          <div key={key}>
                            <dt>{key.replaceAll('_', ' ')}</dt>
                            <dd>{String(value)}</dd>
                          </div>
                        ))}
                      </dl>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </section>
        ) : (
          <>
            <div className="data-label">Payload</div>
            <div className="payload-box">
              {JSON.stringify(request.proposed_payload, null, 2)}
            </div>
          </>
        )}
      </div>
      
      <div className="approval-comment">
        <Field label="Decision reason" required>
          <select
            aria-label="Decision reason"
            value={reasonCode}
            onChange={(event) => setReasonCode(event.target.value)}
          >
            <option value="">Select a reason</option>
            <option value="customer_request_verified">Customer request verified</option>
            <option value="policy_exception_approved">Policy exception approved</option>
            <option value="fraud_risk_confirmed">Fraud risk confirmed</option>
            <option value="insufficient_evidence">Insufficient evidence</option>
            <option value="policy_exception_denied">Policy exception denied</option>
            <option value="customer_request_unverified">Customer request unverified</option>
            <option value="specialist_review_required">Specialist review required</option>
          </select>
        </Field>
        {reasonCode === 'specialist_review_required' ? (
          <Field label="Escalation queue" required>
            <select
              aria-label="Escalation queue"
              value={escalationQueue}
              onChange={(event) => setEscalationQueue(event.target.value)}
            >
              <option value="">Select a queue</option>
              <option value="fraud_operations">Fraud operations</option>
              <option value="disputes">Disputes</option>
              <option value="security">Security</option>
              <option value="customer_support">Customer support</option>
            </select>
          </Field>
        ) : null}
        <Field
          label="Reviewer comment"
          required
          hint="Record why this plan is approved or rejected."
        >
        <Textarea
          aria-label="Reviewer comment"
          resize="vertical"
          placeholder="Add a review note"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        </Field>
      </div>
      
      <div className="card-footer">
        {!request.is_assigned_to_current_reviewer ? (
          <Button
            appearance="secondary"
            className="decision-button"
            onClick={handleClaim}
            disabled={isSubmitting || Boolean(request.assigned_reviewer)}
          >
            {request.assigned_reviewer ? 'Claimed by another reviewer' : 'Claim review'}
          </Button>
        ) : null}
        <Button
          appearance="outline"
          className="decision-button reject-button"
          onClick={() => handleDecision(false)}
          disabled={
            isSubmitting ||
            !request.is_assigned_to_current_reviewer ||
            !rejectionReason ||
            !comment.trim() ||
            (reasonCode === 'specialist_review_required' && !escalationQueue)
          }
        >
          Reject
        </Button>
        <Button
          appearance="primary"
          className="decision-button"
          onClick={() => handleDecision(true)}
          disabled={
            isSubmitting ||
            !request.is_assigned_to_current_reviewer ||
            !approvalReason ||
            !comment.trim()
          }
        >
          Approve
        </Button>
      </div>
    </div>
  );
};

export default ApprovalCard;
