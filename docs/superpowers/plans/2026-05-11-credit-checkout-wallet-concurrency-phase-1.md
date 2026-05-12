# Credit Checkout and Wallet Concurrency Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace auto-applied credit checkout with explicit confirmation, clearer partial-credit payment breakdowns, and reservation-safe wallet handling across multiple sessions.

**Architecture:** Keep quote calculation read-only, then introduce an explicit checkout confirmation seam that decides between `wallet_only`, `wallet_plus_stripe`, and `stripe_only`. Persist credit reservations on payment attempts, use reservation-aware wallet accounting for concurrent sessions, and update the frontend payment card to show total charge, credits applied, and remainder before the user confirms.

**Tech Stack:** FastAPI, SQLAlchemy ORM, Pydantic models, React, TypeScript, Vitest, Pytest, Stripe Checkout

---

## File map

### Backend payment and wallet flow
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/domain/contracts.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

### Frontend payment UI
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/api/client.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/types.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/i18n/translations.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/styles.css`

### Planning artifact
- Create: `/Users/garychu/Dev/VoxDubbingCodex/docs/superpowers/plans/2026-05-11-credit-checkout-wallet-concurrency-phase-1.md`

---

### Task 1: Add explicit checkout contracts and settlement modes

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/domain/contracts.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write the failing backend contract tests**

Add tests that expect checkout confirmation to distinguish:
- `wallet_only`
- `wallet_plus_stripe`
- `stripe_only`

Add test names:

```python
def test_workspace_checkout_confirmation_returns_wallet_only_mode(tmp_path):
    ...

def test_workspace_checkout_confirmation_returns_wallet_plus_stripe_mode(tmp_path):
    ...

def test_workspace_checkout_confirmation_returns_stripe_only_mode(tmp_path):
    ...
```

- [ ] **Step 2: Run the focused tests to verify they fail**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "checkout_confirmation_returns_wallet"
```

Expected:
- failing assertions because the confirmation contract and settlement mode fields do not exist yet

- [ ] **Step 3: Add the new checkout request/response contracts**

Add to `contracts.py`:

```python
class WorkspaceCheckoutConfirmRequest(BaseModel):
    use_credits: bool = True


class WorkspaceCheckoutView(BaseModel):
    ...
    settlement_mode: str | None = None
    total_charge: float = 0.0
    credits_applied: float = 0.0
```

Keep existing fields intact so current callers do not break during the migration.

- [ ] **Step 4: Re-run the focused tests**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "checkout_confirmation_returns_wallet"
```

Expected:
- still failing because the backend behavior is not implemented yet

---

### Task 2: Move credit spending behind explicit confirmation

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/api/main.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write the failing behavior tests**

Add tests that prove:
- enough credits does not auto-unlock when the user merely opens checkout
- enough credits unlocks only after explicit confirmation
- partial-credit checkout creates Stripe for the remainder only after confirmation

Add test names:

```python
def test_start_workspace_checkout_with_enough_credits_does_not_consume_before_confirmation(tmp_path):
    ...

def test_confirm_workspace_checkout_with_enough_credits_unlocks_after_confirmation(tmp_path):
    ...

def test_confirm_workspace_checkout_with_partial_credits_creates_remainder_checkout(tmp_path):
    ...
```

- [ ] **Step 2: Run the focused tests to verify they fail**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "start_workspace_checkout_with_enough_credits or confirm_workspace_checkout_with_enough_credits or confirm_workspace_checkout_with_partial_credits"
```

Expected:
- failures showing the old auto-reserve flow is still active

- [ ] **Step 3: Split quote preview from checkout confirmation**

In `jobs.py`, keep `start_workspace_job_checkout(...)` as a read-oriented preview builder:

```python
def start_workspace_job_checkout(...):
    quote = _build_workspace_quote(...)
    return WorkspaceCheckoutView.model_validate({
        "job_id": job_id,
        "payment_status": presentation.payment_status,
        "unlock_status": presentation.unlock_status,
        "settlement_mode": _preview_settlement_mode(quote),
        "total_charge": quote["total_charge"],
        "credits_applied": quote["credits_applied"],
        "amount_due": quote["amount_due"],
        ...
    })
```

Do not reserve credits here anymore.

- [ ] **Step 4: Add explicit confirmation action**

In `jobs.py`, add:

```python
def confirm_workspace_job_checkout(
    session: Session,
    job_id: str,
    *,
    settings: Settings,
    request: WorkspaceCheckoutConfirmRequest,
    payment_provider: PaymentProvider | None = None,
) -> WorkspaceCheckoutView | None:
    ...
```

Rules:
- `wallet_only` when confirmed credits fully cover the charge
- `wallet_plus_stripe` when credits partially cover it
- `stripe_only` when no credits are used or available
- reserve credits only inside this function
- create Stripe Checkout only for the remainder

- [ ] **Step 5: Add the new API endpoint**

In `main.py`, add:

```python
@app.post("/workspace/jobs/{job_id}/checkout/confirm", response_model=WorkspaceCheckoutView)
def confirm_workspace_job_checkout_endpoint(...):
    ...
```

Leave the existing checkout-read endpoint intact.

- [ ] **Step 6: Re-run the focused tests**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "start_workspace_checkout_with_enough_credits or confirm_workspace_checkout_with_enough_credits or confirm_workspace_checkout_with_partial_credits"
```

Expected:
- PASS

- [ ] **Step 7: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add src/voxdubbing/domain/contracts.py src/voxdubbing/application/jobs.py src/voxdubbing/api/main.py tests/test_pipeline.py
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: require explicit credit checkout confirmation"
```

---

### Task 3: Make wallet reservations safe across concurrent sessions

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/application/jobs.py`
- Test: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`

- [ ] **Step 1: Write the failing concurrency tests**

Add tests for:
- two sessions trying to reserve the same credits
- top-up landing while another checkout reservation is pending
- failed Stripe settlement releasing reserved credits exactly once

Add test names:

```python
def test_confirm_workspace_checkout_prevents_double_reservation_across_sessions(tmp_path):
    ...

def test_wallet_top_up_during_pending_reservation_preserves_available_balance(tmp_path):
    ...

def test_failed_checkout_releases_reserved_credits_once(tmp_path):
    ...
```

- [ ] **Step 2: Run the focused tests to verify they fail**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "double_reservation_across_sessions or top_up_during_pending_reservation or releases_reserved_credits_once"
```

Expected:
- failures because reservation logic is not yet conflict-aware enough

- [ ] **Step 3: Tighten wallet accounting in `jobs.py`**

Refine:

```python
def _credit_position_for_job(...):
    ...

def _reserve_wallet_credits(...):
    ...

def _release_reserved_credits(...):
    ...
```

Implementation rules:
- compute available credits against active reservations
- reject over-reservation if another pending attempt already consumed the available balance
- keep release idempotent using payment metadata markers
- preserve top-up correctness by treating reservations separately from ledger balance

- [ ] **Step 4: Re-run the focused tests**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest tests/test_pipeline.py -k "double_reservation_across_sessions or top_up_during_pending_reservation or releases_reserved_credits_once"
```

Expected:
- PASS

---

### Task 4: Update payment UI for enough-credit and partial-credit flows

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/api/client.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/types.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/i18n/translations.ts`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/styles.css`

- [ ] **Step 1: Write the failing frontend tests**

Add route tests that expect:
- enough credits shows `Confirm and unlock`
- partial credits shows `Total charge`, `Credits applied`, and `Amount due`
- no credits shows `Pay and unlock`

Add test names in `JobWorkspacePage.test.tsx`:

```tsx
it("shows confirm and unlock when credits fully cover the job", async () => {
  ...
});

it("shows full breakdown and confirm remainder when credits partially cover the job", async () => {
  ...
});

it("shows pay and unlock when no credits are available", async () => {
  ...
});
```

- [ ] **Step 2: Run the focused frontend tests to verify they fail**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
```

Expected:
- failures because the current payment card still assumes auto-applied checkout semantics

- [ ] **Step 3: Add frontend API support**

In `client.ts`, add:

```ts
export async function confirmWorkspaceJobCheckout(jobId: string, accessToken?: string) {
  ...
}
```

In `types.ts`, extend the checkout view to include:

```ts
settlement_mode: string | null;
total_charge: number;
credits_applied: number;
```

- [ ] **Step 4: Update the payment card UI**

In `JobWorkspacePage.tsx`, render one summary card that always shows:

- total charge
- credits applied
- amount due

Button mapping:

```tsx
const ctaLabel =
  checkout.settlement_mode === "wallet_only"
    ? t("confirmAndUnlock")
    : checkout.settlement_mode === "wallet_plus_stripe"
      ? t("confirmAndPayRemainder")
      : t("payAndUnlock");
```

Click behavior:
- `wallet_only` -> call confirm endpoint, stay in app, unlock on success
- `wallet_plus_stripe` -> call confirm endpoint, then redirect to Stripe remainder checkout
- `stripe_only` -> same explicit confirm path, then Stripe

- [ ] **Step 5: Re-run the focused frontend tests**

Run:

```bash
npm run test -- src/routes/JobWorkspacePage.test.tsx
npm run build
```

Expected:
- PASS

- [ ] **Step 6: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add frontend/src/api/client.ts frontend/src/types.ts frontend/src/routes/JobWorkspacePage.tsx frontend/src/routes/JobWorkspacePage.test.tsx frontend/src/i18n/translations.ts frontend/src/styles.css
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "feat: clarify credit-backed checkout UI"
```

---

### Task 5: Run end-to-end verification for wallet-only, mixed, and Stripe-only checkout

**Files:**
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py`
- Modify: `/Users/garychu/Dev/VoxDubbingCodex/frontend/src/routes/JobWorkspacePage.test.tsx`

- [ ] **Step 1: Add the final regression cases**

Add coverage for:
- wallet-only unlock confirmation
- mixed credits + Stripe remainder confirmation path
- stale wallet refresh after another session spends credits first

- [ ] **Step 2: Run backend suite**

Run:

```bash
/Users/garychu/Dev/VoxDubbingCodex/.venv/bin/python -m pytest /Users/garychu/Dev/VoxDubbingCodex/tests/test_pipeline.py
```

Expected:
- PASS

- [ ] **Step 3: Run frontend suite**

Run:

```bash
npm run test
npm run build
```

Expected:
- PASS

- [ ] **Step 4: Manual local checkout verification**

Check these scenarios in the running app:
- account with enough credits
- account with partial credits
- account with no credits
- two browser sessions on the same account, with one starting checkout while another opens payment summary

Expected:
- explicit confirmation before credit use
- stable breakdown values
- no double-spend behavior

- [ ] **Step 5: Commit**

```bash
git -C /Users/garychu/Dev/VoxDubbingCodex add tests/test_pipeline.py frontend/src/routes/JobWorkspacePage.test.tsx
git -C /Users/garychu/Dev/VoxDubbingCodex commit -m "test: cover wallet checkout confirmation flows"
```

---

## Spec coverage check

- Explicit confirmation before credit spending: covered by Tasks 1, 2, and 4
- Full and partial credit breakdowns: covered by Tasks 2 and 4
- Multi-session reservation safety and top-up interaction: covered by Task 3
- Shared automation/studio settlement semantics: covered by Task 4

