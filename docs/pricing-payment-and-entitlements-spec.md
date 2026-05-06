# VoxDubbing Pricing, Payment, and Entitlements Spec

## 1. Purpose

This document defines the commercial rules for VoxDubbing:

- how jobs are priced
- when users are charged
- how credits are applied
- what gets unlocked after payment
- how anonymous and registered users differ

This is a product/business rules document, not an API implementation spec.

## 2. Commercial Model

VoxDubbing uses:

- pay-as-you-go pricing for dubbing jobs
- optional prepaid credits for repeat users
- premium cloning charges when voice cloning is used

The product does **not** use subscriptions as the primary model.

## 3. Charge Basis

### 3.1 Standard Dubbing Charge

The final charge is based on:

- **dubbed duration**

Not based on:

- full source video length
- full upload duration
- total project wall-clock processing time

### 3.2 Voice Cloning Charge

Voice cloning is charged separately from standard dubbing.

Charge unit recommendation:

- per cloned speaker used in a job

Possible future variants:

- per clone creation
- per clone regeneration
- tiered cloning quality/package levels

For now, keep it simple:

- one additional cloning charge per speaker clone used in the job

## 4. Price Components

Each job may include:

1. Standard dubbing charge
2. Voice cloning charge
3. Future optional add-ons

Example breakdown:

- Dubbed duration charge
- Clone Speaker A
- Clone Speaker B
- Credits applied
- Remaining amount due

## 5. Price Estimate Rules

### 5.1 Early Estimate

Before processing begins, show:

- estimated dubbed duration
- estimated charge range

This estimate may be approximate.

### 5.2 Refined Estimate

After analysis and before payment, show:

- refined dubbed duration
- refined standard dubbing charge
- cloning charges if any
- credits applied
- final remaining amount

This refined amount is what the user should pay to unlock the result.

## 6. Preview and Payment Rule

VoxDubbing uses a preview-before-payment model.

Rules:

- user may process a job and receive a preview before paying
- preview sample is watermarked
- full result remains locked before successful settlement
- payment unlocks full playback and download

## 7. Unlock Entitlements

### 7.1 Before Payment

User may:

- upload
- process
- review speaker/transcript/segment workflow
- generate preview
- watch watermarked preview

User may not:

- access full final result
- download unlocked output
- remove watermark from preview

### 7.2 After Payment

User may:

- watch full result
- download final video
- access job outputs within retention window

### 7.3 If Credits Fully Cover Cost

If credit balance covers the full job charge:

- no Stripe payment is required
- job unlocks immediately after credit deduction

## 8. Credits Rules

### 8.1 Eligibility

Credits are available to:

- registered users only

Anonymous users may not:

- purchase credits
- store credit balance

### 8.2 Credit Scope

Credits can be used for:

- standard dubbing charges
- voice cloning charges
- future eligible add-ons unless explicitly excluded

### 8.3 Credit Application Order

Recommended rule:

1. calculate final job charge
2. apply available credits automatically unless user disables that behavior later
3. if remaining amount > 0, collect via Stripe Checkout
4. if remaining amount = 0, unlock immediately

### 8.4 Credit Transparency

Always show:

- current balance
- credits applied to job
- remaining balance after settlement
- remaining cash amount due if any

## 9. Anonymous vs Registered Entitlements

## 9.1 Anonymous User

Anonymous users may:

- run Instant Dub
- run Studio Control
- use cloning within the current job
- preview watermarked sample
- pay for one-off job
- download unlocked result during retention window

Anonymous users may not:

- hold credits
- save cloned voices
- reuse cloned voices across jobs
- retain job data beyond retention policy

## 9.2 Registered User

Registered users may:

- hold credits
- save cloned voices
- reuse cloned voices across jobs
- access billing history
- access voice library

## 10. Voice Cloning Entitlements

### 10.1 Anonymous Cloning

Anonymous users may:

- create temporary job-scoped clones
- use them only within the current job

Anonymous users may not:

- save cloned voices for later reuse

### 10.2 Registered Cloning

Registered users may:

- create clones
- save clones
- reuse clones
- delete saved clones

## 11. Payment Flow Rules

### 11.1 Standard Payment Flow

1. User reaches preview
2. System calculates final charge
3. Credits apply if available
4. If balance remains, send user to Stripe Checkout
5. On successful payment, unlock result

### 11.2 Payment Failure

If Stripe payment fails or is canceled:

- preview remains available
- full result remains locked
- user may retry payment

### 11.3 Unlock Timing

Unlock should happen only after:

- successful Stripe confirmation
- or successful credit settlement

## 12. Refund and Retry Policy Guidance

These rules should be finalized later with legal/business input, but product should be designed to support them.

Recommended direction:

- no charge before preview
- payment only to unlock final result
- retry generation before refund when feasible
- clearly define whether clone charges are refundable if clone was successfully created

## 13. Stripe Role in the Product

Stripe Checkout should be used for:

- one-time job settlement
- credit pack purchases

Stripe should not replace the product's internal concept of:

- credits
- entitlements
- voice library permissions
- job unlock state

Those must remain application-level rules.

## 14. Recommended UI Surfaces for Pricing

Pricing must appear in:

1. Landing page summary
2. Upload estimate panel
3. Job summary panel
4. Preview/payment screen
5. Billing page for registered users

## 15. Required User-Facing Messages

The UI should clearly communicate:

- “Preview first, pay only to unlock the full result.”
- “Final charge is based on dubbed duration.”
- “Credits can be used for standard dubbing and cloning.”
- “Voice cloning costs extra.”
- “Anonymous clones are temporary and deleted with the job.”

## 16. Open Business Decisions Still Worth Defining Later

These are narrower than the earlier UX decisions, but still important:

1. exact pricing formula per dubbed minute or second
2. exact clone charge amount
3. minimum billable dubbed duration or rounding rules
4. tax handling by jurisdiction
5. whether preview generation is rate-limited for abuse prevention
6. whether multiple preview regenerations incur additional cost

## 17. Recommended Next Deliverables

1. Credit pack design and billing page spec
2. Payment state matrix
3. Refund/support policy draft
4. Entitlement-to-backend mapping
