# Credit Checkout and Wallet Concurrency Design

## Context

The current checkout flow auto-applies wallet credits during job checkout creation. That is convenient, but it is not strong enough for product trust or multi-session safety.

Today the system can:

- auto-reserve credits without an explicit user confirmation
- create Stripe checkout only for the remaining balance
- release reserved credits if the payment fails

Those mechanics are useful, but the user-facing contract is too implicit and the concurrency model needs to be made explicit before we keep building on it.

## Goals

- Require explicit user confirmation before any credits are spent
- Show a clear payment breakdown when credits fully or partially cover a job
- Support mixed settlement cleanly:
  - credits only
  - credits plus Stripe remainder
  - Stripe only
- Make the wallet safe when the same account is active in multiple browser sessions
- Allow top-ups to happen concurrently without double-spending credits

## Non-Goals

- Changing the pricing formula itself
- Changing credit pack products
- Introducing subscriptions
- Replacing Stripe Checkout with a custom card form

## Product Rules

### Rule 1: Credits are a payment method, not an automatic discount

Wallet credits must never be silently consumed when a user merely arrives at checkout.

Credits may be reserved only after the user presses an explicit confirmation action.

### Rule 2: Full-credit jobs still require confirmation

If the wallet covers the full charge, the job must not unlock automatically.

The user should see:

- total charge
- credits applied
- amount due = 0

Then they confirm with a single action such as:

- `Confirm and unlock`

### Rule 3: Partial-credit jobs show a full breakdown

If the wallet does not fully cover the job, the user should see:

- total charge
- dubbing charge
- cloning charge
- credits applied
- amount due

Then they confirm with a single action such as:

- `Confirm and pay remainder`

After confirmation:

- credits are reserved
- Stripe Checkout is created only for the remainder

### Rule 4: Wallet balance must be safe across multiple sessions

If the same account is open in multiple sessions, one session must not be able to spend credits already committed by another session.

This requires reservation semantics, not best-effort subtraction.

## Payment Model

### Quote

The quote remains the source of pricing truth:

- `total_charge`
- `credits_applied`
- `amount_due`

But `credits_applied` becomes a preview of what would be used if the user confirms, not an already-consumed amount.

### Reservation States

Every checkout that intends to use credits should move through an explicit reservation lifecycle:

1. `pending`
2. `consumed`
3. `released`

Definitions:

- `pending`: credits have been reserved and cannot be used elsewhere
- `consumed`: credits became part of a successful settlement
- `released`: credits were returned because checkout failed, expired, or was cancelled

## Wallet Accounting Model

### Conceptual balances

We need three conceptual values:

- `ledger_balance`
- `reserved_balance`
- `available_balance`

Definitions:

- `ledger_balance`: credits currently in the wallet after settled top-ups and settled consumption entries
- `reserved_balance`: credits currently held by active payment attempts
- `available_balance`: credits that a new checkout may spend now

Formula:

- `available_balance = ledger_balance - reserved_balance`

### Important behavior

- Starting a credit-backed checkout decreases `available_balance`
- A top-up increases `ledger_balance`
- A release increases `available_balance`
- A consume finalizes the reservation and keeps the wallet consistent without double-restoring credits

## Concurrency Model

### Problem

The same account can be active in:

- Session A creating job checkout
- Session B creating another job checkout
- Session C topping up credits

Without atomic reservation, A and B can both believe the same credits are available.

### Required database behavior

Credit reservation must be atomic at the wallet row level.

The reservation step must:

1. load the wallet in a transaction
2. compute current available balance after active reservations
3. verify requested reserve amount is still available
4. write the reservation
5. create or update the payment attempt
6. commit together

If the reserve fails because another session consumed the remaining balance first, the user-facing checkout flow must refresh the quote and show the newly reduced available credits.

### Top-ups during active reservations

Top-ups should be allowed at any time.

If a top-up lands while another checkout has a pending reservation:

- the top-up increases `ledger_balance`
- active reservations remain unchanged
- the newly available amount becomes visible to later checkouts

No active checkout should be invalidated solely because a top-up happened elsewhere.

## UX Design

### Shared payment card

Use one payment summary component for all job checkouts.

Always show:

- total charge
- dubbing charge
- cloning charge when present
- credits applied
- amount due

### Case A: Credits fully cover the job

Show:

- total charge
- credits applied
- amount due = 0

Primary action:

- `Confirm and unlock`

Behavior:

- creates a wallet-backed payment attempt
- reserves credits
- marks payment settled internally
- unlocks the job

No Stripe redirect is needed.

### Case B: Credits partially cover the job

Show:

- total charge
- credits applied
- amount due > 0

Primary action:

- `Confirm and pay remainder`

Behavior:

- reserves credits
- creates Stripe Checkout for the remainder
- returns user to unlocked job after successful Stripe settlement

### Case C: No credits available

Show:

- total charge
- credits applied = 0
- amount due = total charge

Primary action:

- `Pay and unlock`

Behavior:

- current Stripe-only path

## Backend Design Changes

### 1. Separate preview from commit

Quote generation remains read-only.

Credit reservation must move behind an explicit confirmation seam instead of happening automatically in `start_workspace_job_checkout(...)`.

### 2. Introduce explicit checkout confirmation semantics

Recommended backend shape:

- quote/read endpoint remains as-is
- new confirmation action decides how to settle:
  - wallet only
  - wallet plus Stripe
  - Stripe only

Conceptually:

- `confirm_workspace_job_checkout(...)`

This action should:

- re-read current wallet state transactionally
- recompute effective credit application
- reserve credits if needed
- create payment attempt
- either unlock immediately or open Stripe Checkout

### 3. Payment attempt metadata

Payment attempts should store enough state to explain and reconcile settlement:

- reserved credits amount
- wallet id
- settlement mode:
  - `wallet_only`
  - `wallet_plus_stripe`
  - `stripe_only`
- quote snapshot used for confirmation

### 4. Release path

Any failed, cancelled, or expired external checkout must release reservations exactly once.

Release logic must stay idempotent.

### 5. Consumption path

On successful settlement:

- wallet-only checkout consumes reserved credits and unlocks
- mixed checkout consumes reserved credits and marks Stripe remainder as settled

## Frontend Design Changes

### Automation and Studio should share the same settlement contract

The UI surface can differ in layout, but the payment semantics should be identical.

### Payment summary language

Prefer simple labels:

- `Total charge`
- `Credits applied`
- `Amount due`

Support rows:

- `Dubbing charge`
- `Voice cloning`

### Confirmation language

Use explicit labels:

- `Confirm and unlock`
- `Confirm and pay remainder`
- `Pay and unlock`

Avoid auto-action wording that implies credits were already spent.

## Error and Race Handling

### Wallet changed before confirmation

If another session spent credits first:

- checkout confirmation should fail gracefully
- backend returns refreshed quote data
- frontend updates the payment card and explains that wallet availability changed

### Wallet changed while Stripe checkout is open

Once credits are reserved, other sessions cannot spend them.

So Stripe completion should still settle against the original reservation.

### Duplicate confirmation clicks

Confirmation must be idempotent enough to avoid creating multiple active reservations for the same intended checkout.

We should either:

- reuse the active processing payment attempt
- or reject duplicate confirmation while one is already pending

## Migration Strategy

1. keep existing quote display
2. move credit reservation out of automatic checkout creation
3. add explicit confirmation action
4. update frontend buttons and copy
5. verify multi-session wallet behavior with tests

## Testing Requirements

### Backend

- enough credits does not auto-consume before confirmation
- enough credits unlocks only after explicit confirmation
- partial credits reserve only the credited portion
- Stripe remainder equals the post-credit amount due
- failed Stripe checkout releases reserved credits
- two concurrent sessions cannot reserve the same credits twice
- top-up during active reservation preserves reservation correctness

### Frontend

- enough-credit checkout shows `Confirm and unlock`
- partial-credit checkout shows total, credits applied, and amount due
- no-credit checkout shows `Pay and unlock`
- stale wallet state refreshes the breakdown instead of silently failing

## Recommendation

Adopt explicit credit-confirmation checkout with reservation-based wallet concurrency.

That gives us:

- better trust
- clearer payment UX
- safer multi-session behavior
- a clean foundation for future wallet features
