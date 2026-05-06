# VoxDubbing Data Retention and Legal UX Spec

## 1. Purpose

This document defines the user-facing data lifecycle and legal/policy design requirements for VoxDubbing.

It focuses on:

- retention behavior
- deletion expectations
- cloned voice storage rules
- required legal surfaces
- trust messaging in the product

## 2. Core Retention Policy

### 2.1 Standard Job Data

Standard job data is automatically deleted after:

- 24 hours

This includes, unless otherwise exempted:

- uploaded source media
- extracted audio
- intermediate analysis artifacts
- preview outputs
- final unlocked outputs
- temporary job metadata needed only for that job

### 2.2 Registered Saved Clone Exception

Saved cloned voices for registered users are not deleted on the 24-hour job schedule.

They remain stored:

- until the user deletes them

### 2.3 Anonymous Clone Exception

Anonymous cloned voices are temporary job-scoped assets.

They are deleted:

- with the rest of the anonymous job data after the retention window

## 3. Product Rules for Retention

### 3.1 Anonymous Jobs

Anonymous jobs:

- may be created without account
- remain accessible for 24 hours
- are deleted automatically after expiration

### 3.2 Registered Jobs

The current design focuses on anonymous 24-hour retention clearly.

Registered users may later have longer job retention, but current product messaging should not promise that until policy is defined.

For now:

- cloned voices persist if saved
- job retention outside the 24-hour anonymous case should be defined carefully before launch

## 4. User-Facing Retention Messaging

The product should communicate the policy early and repeatedly.

Required places:

1. Home / trust section
2. Upload / New Job screen
3. Job Overview
4. Preview & Export
5. Voice cloning flow
6. Legal and privacy documents

Recommended user-facing copy:

- “Standard job data is deleted after 24 hours.”
- “Anonymous cloned voices are temporary and deleted with the job.”
- “Saved cloned voices remain in your account until you delete them.”

## 5. Expiry UX

### 5.1 Countdown

The product should show:

- remaining time before job deletion

Best locations:

- Job Overview
- Export screen

### 5.2 Expiry Warning

When job is near expiry:

- remind user to download the result

### 5.3 Expired State

After deletion:

- clearly explain that data has been removed
- provide CTA to start a new job

## 6. Voice Cloning Legal/Trust Considerations

Voice cloning needs stronger disclosures than ordinary dubbing.

The product should communicate:

- cloning costs extra
- cloning quality depends on source/reference quality
- anonymous clones are temporary
- saved clones remain until user deletes them
- users are responsible for rights and consent to use provided voice material

## 7. Required Legal Surfaces

The product should include at minimum:

1. Terms of Service
2. Privacy Policy
3. Acceptable Use Policy
4. Voice Cloning Policy
5. Copyright and Rights Responsibility Notice

## 8. Recommended Content of Each Legal Surface

### 8.1 Terms of Service

Should cover:

- service use terms
- payment and credits basics
- preview/unlock model
- user responsibility for uploaded content
- limitations of liability

### 8.2 Privacy Policy

Should cover:

- what user data is collected
- how uploaded media is processed
- retention and deletion behavior
- third-party processors such as payment providers

### 8.3 Acceptable Use Policy

Should cover:

- prohibited uses
- abusive or deceptive uses
- harmful synthetic media misuse

### 8.4 Voice Cloning Policy

Should cover:

- requirement for lawful use and permission
- temporary versus persistent voice storage
- user responsibility for reference audio
- additional clone fees

### 8.5 Copyright and Rights Responsibility Notice

Should cover:

- user responsibility for translation, dubbing, and distribution rights
- ownership/licensing of uploaded content
- liability boundary for the platform

## 9. Payment and Legal Relationship

Because users pay only to unlock the full result, the product must ensure:

- pricing is shown clearly before payment
- preview is available before settlement
- legal pages are accessible before purchase

The payment flow should not bury legal consent in a confusing way.

## 10. Multilingual Legal and Retention UX

Because the product UI is multilingual:

- legal and retention messaging must also be localizable
- privacy, retention, and clone disclosures should be available in supported UI languages where feasible
- deletion countdowns, dates, and times must be locale-aware

## 11. Product UI Requirements Derived from Legal Policy

The UI must support:

- visible retention countdown
- accessible legal footer links
- clone consent messaging
- differentiated messaging for anonymous vs registered clone persistence
- clear locked/unlocked result states

## 12. Sensitive Moments Requiring Good Copy

The product needs especially careful wording at:

1. Upload start
2. Clone initiation
3. Payment screen
4. Expiry warning
5. Expired result state

These moments should be calm, direct, and non-deceptive.

## 13. Recommended V1 Policy Boundaries

For V1, avoid over-promising:

- do not promise unlimited storage
- do not promise indefinite project access unless implemented
- do not imply anonymous data persists beyond 24 hours
- do not imply clone quality is guaranteed

## 14. Open Policy Questions for Later Legal Review

1. whether registered non-clone job data also follows 24-hour deletion or a longer retention
2. whether users can manually delete jobs early
3. how charge disputes interact with unlocked deliverables
4. whether generated outputs remain downloadable after refund, if any
5. jurisdiction-specific privacy or synthetic-media disclosure requirements

## 15. Recommended Next Deliverables

1. Legal page outlines
2. Retention countdown UX copy set
3. Clone consent modal copy
4. Account/data deletion policy decisions for registered jobs
