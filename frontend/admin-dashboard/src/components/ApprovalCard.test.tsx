import { fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { describe, expect, it, vi } from 'vitest';

import ApprovalCard from './ApprovalCard';

describe('ApprovalCard', () => {
  it('renders plan permissions and exact side effects before approval', async () => {
    const onDecision = vi.fn(async () => undefined);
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
          onDecision={onDecision}
        />
      </FluentProvider>,
    );

    expect(screen.getByText('Block the compromised card')).toBeTruthy();
    expect(screen.getByText('card:block')).toBeTruthy();
    expect(screen.getByText('card-demo-4242')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
    expect(onDecision).toHaveBeenCalledWith('thread-1', true, '');
  });
});
