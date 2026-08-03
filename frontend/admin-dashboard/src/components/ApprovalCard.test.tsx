import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';

import ApprovalCard from './ApprovalCard';

afterEach(cleanup);

describe('ApprovalCard', () => {
  it('renders plan permissions and exact side effects before approval', async () => {
    const onDecision = vi.fn(async () => undefined);
    const onClaim = vi.fn(async () => undefined);
    render(
      <FluentProvider theme={webDarkTheme}>
        <ApprovalCard
          request={{
            approval_id: 'approval-1',
            thread_id: 'thread-1',
            customer_id: 'customer-1',
            action_type: 'PLAN_APPROVAL',
            action_summary: 'Secure the card and dispute the transaction',
            risk_level: 'high',
            requested_at: '2026-07-28T10:00:00Z',
            queue_name: 'fraud_review',
            assigned_reviewer: 'reviewer-subject',
            is_assigned_to_current_reviewer: true,
            proposed_payload: {
              goal: 'Block the card and open the dispute',
              plan_id: 'plan-1',
              plan_revision: 2,
              expires_at: '2026-07-28T10:15:00Z',
              steps: [
                {
                  step_id: 'block_card',
                  title: 'Block the compromised card',
                  tool_name: 'block_card',
                  risk_level: 'high',
                  required_permissions: ['card:block'],
                  exact_side_effect: {
                    card_id: 'card-demo-4242',
                    reason: 'Unauthorized transaction',
                  },
                  expected_result: 'The selected card is blocked exactly once',
                },
              ],
            },
          }}
          onClaim={onClaim}
          onDecision={onDecision}
        />
      </FluentProvider>,
    );

    expect(screen.getByText('Block the compromised card')).toBeTruthy();
    expect(screen.getByText('card:block')).toBeTruthy();
    expect(screen.getByText('card-demo-4242')).toBeTruthy();

    fireEvent.change(screen.getByLabelText('Decision reason'), {
      target: { value: 'customer_request_verified' },
    });
    fireEvent.change(screen.getByLabelText('Reviewer comment'), {
      target: { value: 'Customer identity and request verified' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    expect(onDecision).toHaveBeenCalledWith(
      'thread-1',
      true,
      'Customer identity and request verified',
      'customer_request_verified',
      undefined,
    );
  });

  it('requires an explicit claim before decision controls are enabled', () => {
    const onClaim = vi.fn(async () => undefined);
    render(
      <FluentProvider theme={webDarkTheme}>
        <ApprovalCard
          request={{
            approval_id: 'approval-2',
            thread_id: 'thread-2',
            customer_id: 'customer-2',
            action_type: 'BLOCK_CARD',
            action_summary: 'Block a card',
            risk_level: 'high',
            requested_at: '2026-07-28T10:00:00Z',
            queue_name: 'fraud_review',
            assigned_reviewer: '',
            is_assigned_to_current_reviewer: false,
            proposed_payload: {},
          }}
          onClaim={onClaim}
          onDecision={vi.fn(async () => undefined)}
        />
      </FluentProvider>,
    );

    expect((screen.getByRole('button', { name: 'Approve' }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Claim review' }));
    expect(onClaim).toHaveBeenCalledWith('thread-2');
  });
});
