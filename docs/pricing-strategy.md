# VoxDubbing Pricing Strategy

## 1. Purpose

This document defines the recommended launch pricing strategy for VoxDubbing:

- how we price the product
- why the pricing should look this way
- how it compares to the market
- what should appear on the public pricing page
- which parts are launch-ready versus future pricing layers

This is the commercial strategy document. It sits above the implementation-facing spec in `/Users/garychu/Dev/VoxDubbingCodex/docs/pricing-payment-and-entitlements-spec.md`.

## 2. Executive Summary

### Recommended launch model

- Primary model: pay-as-you-go, priced by dubbed duration
- Secondary model: prepaid credits for repeat users
- Premium add-on: per-speaker voice cloning charge
- No subscription requirement for standard use
- Preview before payment

### Recommended launch prices

- Standard dubbing: **$1.79 per dubbed minute**
- Voice cloning: **+$3.99 per cloned speaker used in the job**
- Credit packs:
  - **$15 gets $16.50 credits**
  - **$49 gets $56 credits**
  - **$99 gets $118 credits**

### Recommended public promise

- Pay only for the parts you dub
- Preview before you pay
- No subscription required
- Credits save money for repeat use

## 3. Market Context

The current market clusters into three patterns:

### 3.1 Subscription-led creator tools

Examples:

- HeyGen pricing is subscription-first, with dubbing included or bundled into broader plans.
- Captions is also subscription-first.
- ElevenLabs is largely credits/subscription-led across a broader AI media suite.

Implication for us:

- these products are strong competitors for creators
- but they do not make the unit economics of dubbing especially legible
- VoxDubbing can win on clarity by offering straightforward pay-per-use pricing

### 3.2 Minute-based localization tools

Examples:

- Rask publishes included-minute plans and extra-minute pricing
- Wavel publishes credit-to-minute conversion for dubbing
- ElevenLabs Dubbing Studio also exposes minute-based cost logic in credits

Implication for us:

- the market already accepts minute-based dubbing pricing
- billing on dubbed duration is understandable and defensible

### 3.3 High-touch and enterprise dubbing

Examples:

- ElevenLabs Productions offers a much more expensive human-assisted dubbing service

Implication for us:

- there is room above self-serve AI pricing for enterprise, compliance, glossary, and managed-service packages later
- we do not need to solve enterprise pricing publicly in V1

## 4. Market Anchors

These are the most useful pricing anchors for the current market:

| Product | Visible pricing signal | What it suggests |
| --- | --- | --- |
| HeyGen | Subscription plans with bundled translation/dubbing minutes | Subscription bundling is common, but opaque for cost-per-job buyers |
| Rask | `$60/mo` for `25 min`, `$150/mo` for `100 min`, extra minutes at `$3/min` | Self-serve dubbing is commonly worth around `$2+` per minute |
| Wavel | `3 credits = 1 min dubbing` with subscription credit packs | Credits-based billing is familiar if conversion is simple |
| ElevenLabs Dubbing | Cost shown per minute in credits, varies by watermark/editor mode | Users accept premium pricing for higher-control dubbing |

### Strategic read

For VoxDubbing, the best opening position is:

- more transparent than subscription-led competitors
- simpler than credit-only systems
- cheaper and easier to understand than managed dubbing
- premium enough to avoid looking low-trust

## 5. Pricing Principles

### 5.1 Price the outcome users actually buy

Users are buying:

- localized dubbed output

They are not buying:

- source video length
- compute time
- the number of internal workflow stages

So pricing should stay tied to:

- dubbed duration

### 5.2 Keep the base price legible

The base answer to "what does this cost?" should fit in one sentence:

- `$1.79 per dubbed minute`

### 5.3 Keep premium charges explainable

Users will accept extra charges if the reason is obvious.

Good:

- "Voice cloning adds a per-speaker charge."

Bad:

- many tiny add-ons that feel like hidden toll booths

### 5.4 Let repeat users save money without forcing subscriptions

Credits should feel like:

- convenience
- predictable spend
- better effective rate

They should not feel mandatory.

### 5.5 Show value before payment

Preview-before-payment is already a core product trust mechanism. Pricing should reinforce that:

- see preview
- see exact refined charge
- then pay to unlock full result

## 6. Recommended Launch Offer

## 6.1 Standard Dubbing

### Public price

- **$1.79 per dubbed minute**

### Billing basis

- charged only on the portions marked for dubbing
- billed by final dubbed duration
- rounded in small increments internally as needed

### Why this number

- strong enough margin versus commodity expectations
- below very high-touch dubbing offerings
- more transparent than subscription bundles
- easier to explain than a complex credit formula

## 6.2 Voice Cloning

### Launch recommendation

- **+$3.99 per cloned speaker used in the job**

### Why this launch choice

This is the best launch choice because it matches both:

- the product story
- the current implementation model

Right now the commerce system already supports:

- one cloning charge per speaker used in the job

That means this public pricing can be truthful on day one.

### Important note

There is a tempting future model with separate prices for:

- temporary job-only clone
- saved reusable clone

That is commercially interesting, but it should be a later pricing evolution. For launch, one simple per-speaker cloning fee is better.

## 6.3 Credits

### Public framing

- Buy credits to lower your effective rate and speed up repeat work.

### Recommended packs

| Pack | Customer pays | Credits received | Effective bonus |
| --- | ---: | ---: | ---: |
| Starter | $15 | $16.50 | 10% |
| Creator | $49 | $56.00 | 14% |
| Studio | $99 | $118.00 | 19% |

### Why this shape works

- small pack is low-friction
- middle pack is the realistic default
- larger pack rewards repeat usage without forcing commitment

### Credit behavior

- credits apply automatically to eligible charges
- credits can cover both dubbing and cloning
- if credits fully cover the job, no external payment is needed

## 6.4 Enterprise

### Public pricing position

- **Custom**

### When enterprise pricing begins to make sense

- larger monthly volume
- team workflows
- controlled terminology / glossary requirements
- procurement / invoicing needs
- SLA and support expectations

V1 public page should not expose a complicated enterprise matrix. A simple "Contact sales" route is enough.

## 7. What We Should Not Do at Launch

Avoid these launch patterns:

- subscription as the primary path
- unlimited dubbing language like "all-you-can-dub"
- very low headline prices such as sub-$1/min just to look cheap
- separate charges for every editing or review action
- hard registration wall before standard dubbing

These create either:

- trust problems
- margin problems
- or product/price complexity that the current experience does not need

## 8. Recommended Public Pricing Model

This is the actual recommended launch offer:

| Item | Price | Notes |
| --- | --- | --- |
| Standard dubbing | **$1.79 / dubbed minute** | Pay only for the parts you dub |
| Voice cloning | **+$3.99 / speaker** | Charged only when cloning is used |
| Watermarked preview | **Included** | Preview before payment |
| Credits | **Optional** | Better effective rate for repeat users |
| Enterprise | **Custom** | Higher volume, team, or managed workflows |

## 9. Pricing Page Messaging Strategy

The pricing page should emphasize four messages:

1. No subscription required
2. Preview before payment
3. Pay only for dubbed duration
4. Credits save money for repeat use

That keeps the page aligned with the real strengths of the product.

## 10. Launch Copy Guardrails

Avoid public wording like:

- "unlimited"
- "perfect lip sync"
- "perfect voice preservation"
- "free cloning"

Prefer wording like:

- "matched voices included"
- "clone voices for closer identity preservation"
- "preview before you pay"
- "pay only for the parts you dub"

## 11. Implementation Alignment

The current codebase already has billing fields for:

- per-minute dubbing rate
- per-speaker cloning rate
- credit packs

Relevant settings live in:

- `/Users/garychu/Dev/VoxDubbingCodex/src/voxdubbing/infrastructure/settings.py`

### Recommended launch config targets

When we are ready to align implementation to this strategy, the likely settings should move toward:

- `VOXDUBBING_BILLING_DUBBING_RATE_PER_MINUTE=1.79`
- `VOXDUBBING_BILLING_CLONE_RATE_PER_SPEAKER=3.99`
- `VOXDUBBING_BILLING_CREDIT_PACKS=starter|16.5|15|Starter pack;creator|56|49|Creator pack;studio|118|99|Studio pack`

Note:

- the credit system currently behaves like stored monetary value, which is good for this model
- keeping prices aligned with the implementation will make the public pricing page much safer to ship

## 12. Measurement Plan

After launch, watch:

- preview-to-payment conversion
- average dubbed minutes per paid job
- cloning attach rate
- credit pack attach rate
- repeat purchase rate
- refund / dispute signals
- price complaints versus quality complaints

## 13. Pricing Experiments After Launch

The first experiments should be small and controlled:

### Experiment A: Base dubbing rate

- test `$1.79` vs `$1.99`

### Experiment B: Cloning fee

- test `$3.99` vs `$4.99`

### Experiment C: Credit pack shape

- test whether the middle pack should be more aggressively discounted

### Experiment D: Minimum billable increment

- evaluate whether shorter clips need a minimum charge floor

## 14. Final Recommendation

Launch with:

- **$1.79 per dubbed minute**
- **+$3.99 per cloned speaker**
- **optional discounted credit packs**
- **preview before payment**
- **no subscription requirement**

That is the clearest, most market-believable, and most implementation-friendly pricing model for VoxDubbing right now.

## 15. Source Links

- [HeyGen pricing and subscriptions](https://help.heygen.com/en/articles/9204682-heygen-pricing-plans-and-subscriptions-explained-what-you-need-to-know)
- [Rask pricing](https://www.rask.ai/pricing)
- [Wavel pricing](https://wavel.ai/pricing)
- [ElevenLabs dubbing costs](https://help.elevenlabs.io/hc/en-us/articles/23338815703697-How-much-does-Dubbing-cost)
- [ElevenLabs dubbing overview](https://elevenlabs.io/docs/overview/capabilities/dubbing)
