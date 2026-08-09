import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const approval = {
  approval_id: 'approval-accessibility',
  thread_id: 'thread-accessibility',
  customer_id: 'customer-masked-4242',
  action_type: 'BLOCK_CARD',
  action_summary: 'Block the compromised card',
  risk_level: 'high',
  proposed_payload: { card_id: 'card-masked-4242', reason: 'Unauthorized transaction' },
  queue_name: 'fraud_review',
  assigned_reviewer: '',
  is_assigned_to_current_reviewer: false,
  requested_at: '2026-08-02T00:00:00Z',
};

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    window.bankingAuth = { getAccessToken: async () => 'local-accessibility-token' };
  });
  await page.route('**/api/v1/approvals/pending', async (route) => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ approvals: [approval] }) });
  });
});

test('approval queue meets automated WCAG checks and keyboard reachability', async ({ page }) => {
  await page.goto('/approvals');
  await expect(page.getByRole('heading', { name: 'Pending Approvals' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Claim review' })).toBeVisible();

  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(results.violations).toEqual([]);

  await page.keyboard.press('Tab');
  await expect(page.locator(':focus')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
