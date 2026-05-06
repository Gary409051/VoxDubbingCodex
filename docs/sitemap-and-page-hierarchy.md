# VoxDubbing Sitemap and Page Hierarchy

## 1. Purpose

This document defines the product information architecture for VoxDubbing:

- top-level pages
- job workspace structure
- anonymous versus registered entry points
- core navigation relationships
- recommended V1 page scope

The goal is to keep the product easy to understand while supporting both:

- fast one-off dubbing
- more deliberate studio-style control

## 2. Sitemap Principles

1. The product should feel centered around a single job workspace
2. Anonymous users should be able to get to value without account friction
3. Registered users should gain persistence and premium tools, not a different product
4. Advanced functions should live inside the job workspace, not in separate disconnected tools
5. Legal, pricing, and trust pages should be visible but not intrusive
6. Multilingual UI must be supported across all primary routes

## 3. Top-Level Sitemap

```mermaid
flowchart TD
    A["Home"] --> B["Upload / New Job"]
    A --> C["Pricing"]
    A --> D["Sign In / Register"]
    A --> E["Legal"]
    A --> L["UI Language Selector"]

    D --> F["Dashboard"]
    F --> B
    F --> G["Credits & Billing"]
    F --> H["Voice Library"]
    F --> I["Job History"]
    F --> J["Account Settings"]

    B --> K["Job Workspace"]

    K --> K1["Overview"]
    K --> K2["Speakers"]
    K --> K3["Script"]
    K --> K4["Segment Workbench"]
    K --> K5["Preview & Export"]

    E --> E1["Terms of Service"]
    E --> E2["Privacy Policy"]
    E --> E3["Acceptable Use Policy"]
    E --> E4["Voice Cloning Policy"]
    E --> E5["Copyright & Rights Notice"]
```

## 4. Primary Navigation Model

## 4.1 Anonymous Navigation

Anonymous users need a very short path:

- Home
- Upload / New Job
- Job Workspace
- Pricing
- Legal
- Sign In

They do not need a dashboard as a primary concept.

### Anonymous primary nav

- Upload
- Pricing
- Sign In
- UI language switcher

### Anonymous secondary nav

- Terms
- Privacy
- Voice cloning policy
- Sign in to save cloned voices

## 4.2 Registered Navigation

Registered users need persistence and account-level management.

### Registered primary nav

- New Job
- Dashboard
- Credits & Billing
- Voice Library
- Account
- UI language switcher

### Registered secondary nav

- Pricing
- Legal
- Support

## 5. V1 Page Hierarchy

## 5.1 Public Pages

### Home

Purpose:

- explain value
- invite upload
- explain preview-before-payment
- explain no-subscription model
- allow global UI language switching

### Pricing

Purpose:

- explain pay-as-you-go
- explain optional credits
- explain voice cloning as premium

### Sign In / Register

Purpose:

- account access
- upgrade path for cloning and credits

### Legal Hub

Purpose:

- provide access to all legal and policy pages

## 5.2 Job Pages

### Upload / New Job

Purpose:

- create a job
- choose language and workflow mode

Important distinction:

- UI language is separate from source language and target dubbing language

This page should support both anonymous and registered users.

### Job Workspace

Purpose:

- keep the whole operational flow inside one workspace

Tabs:

- Overview
- Speakers
- Script
- Segment Workbench
- Preview & Export

This is the most important page family in the product.

## 5.3 Registered-Only Pages

### Dashboard

Purpose:

- starting point for repeat users
- recent jobs
- credits summary
- quick access to new job

### Job History

Purpose:

- list previous jobs
- access completed jobs still retained
- support re-entry to in-progress jobs

This may be merged into Dashboard in V1 if needed.

### Credits & Billing

Purpose:

- show current credit balance
- purchase credits
- view transaction history
- view invoices and Stripe-backed payment history

### Voice Library

Purpose:

- manage saved cloned voices
- reuse them in future jobs
- delete voices if needed

### Account Settings

Purpose:

- profile
- authentication
- billing preferences
- retention preferences if offered later

## 6. Job Workspace Architecture

The job workspace should function like a compact production studio.

It must also support multilingual UI and mixed-language content rendering throughout the workspace.

```mermaid
flowchart LR
    A["Job Workspace"] --> B["Overview"]
    A --> C["Speakers"]
    A --> D["Script"]
    A --> E["Segment Workbench"]
    A --> F["Preview & Export"]

    B --> B1["Status / Progress"]
    B --> B2["Cost / Expiry Summary"]
    B --> B3["Processing Timeline"]

    C --> C1["Speaker Review"]
    C --> C2["Boundary Adjustment"]
    C --> C3["Voice Assignment"]
    C --> C4["Clone Source Options"]

    D --> D1["Source Transcript"]
    D --> D2["Translated Script"]
    D --> D3["Selective Dub Regions"]
    D --> D4["Segmentation Review"]

    E --> E1["Targeted Segment Fixes"]
    E --> E2["Regenerate Segment"]
    E --> E3["Approve Segment"]

    F --> F1["Preview Sample"]
    F --> F2["Payment Summary"]
    F --> F3["Unlock Full Result"]
    F --> F4["Download / Export"]
```

## 7. Page-by-Page Hierarchy

## 7.1 Home

Subsections:

- Hero
- How it works
- Instant Dub vs Studio Control
- Pricing summary
- Trust and retention note
- FAQ
- Footer legal links

## 7.2 Upload / New Job

Subsections:

- File upload area
- Source/target language controls
- Mode selector
- Optional advanced scope toggle
- Estimated price summary
- Retention and account notes

## 7.3 Job Workspace: Overview

Subsections:

- Job header
- Video preview
- Progress rail
- Current action panel
- Cost and retention summary
- Next-step CTA

## 7.4 Job Workspace: Speakers

Subsections:

- Waveform timeline
- Speaker cards
- Speaker count control
- Anchor region tools
- Voice assignment summary
- Clone source options
- Temporary vs saved clone messaging

## 7.5 Job Workspace: Script

Subsections:

- Source transcript
- Translation display
- Region selection
- Scope controls
- Dub vs keep-original markers
- Segmentation review controls

## 7.6 Job Workspace: Segment Workbench

Subsections:

- Segment browser
- Selected segment detail
- Transcript override
- Translation override
- Voice/TTS controls
- Segment regeneration
- Version comparison
- Approve and return

## 7.7 Job Workspace: Preview & Export

Subsections:

- Preview player
- Original player
- A/B toggle
- Pricing/final settlement panel
- Unlock CTA
- Download/export area

## 7.8 Dashboard

Subsections:

- Welcome header
- New job CTA
- Recent jobs
- Credit balance summary
- Voice library shortcut
- Billing shortcut

## 7.9 Credits & Billing

Subsections:

- Current balance
- Buy credits cards
- Transaction history
- Payment history
- Invoices

## 7.10 Voice Library

Subsections:

- Saved cloned voices
- Voice details
- Usage history
- Delete/archive controls

## 8. Navigation Behavior Rules

## 8.1 Home to Upload

Primary CTA everywhere should eventually lead to:

- Upload / New Job

Users should not have to decide between too many entry points.

## 8.2 Upload to Job Workspace

Once a file is submitted, the user should enter the job workspace immediately.

Do not send them through intermediate administrative pages.

## 8.3 Job Workspace Persistence

Users should remain in the same workspace URL while the job progresses through:

- processing
- review
- preview
- payment
- export

This gives the product a stronger sense of continuity.

## 8.4 Gated Navigation

Anonymous users who click:

- Buy credits
- Save voice permanently

should be routed to:

- Sign In / Register with contextual explanation

Not to a generic auth wall without explanation.

UI language switching should never be gated by authentication.

## 9. V1 Recommended IA Scope

To keep the initial product manageable, V1 should emphasize these pages:

### Must-have pages

- Home
- Pricing
- Sign In / Register
- Upload / New Job
- Job Workspace
- Credits & Billing
- Voice Library
- Legal pages

### Optional to collapse into other pages in V1

- Job History as part of Dashboard
- Account Settings as minimal profile page

### Avoid adding in V1

- complex admin consoles
- separate technical debug pages
- too many nested settings pages

## 10. URL Structure Recommendation

Suggested URL shape:

- `/`
- `/pricing`
- `/signin`
- `/register`
- `/jobs/new`
- `/jobs/{job_id}`
- `/jobs/{job_id}/overview`
- `/jobs/{job_id}/speakers`
- `/jobs/{job_id}/script`
- `/jobs/{job_id}/segments`
- `/jobs/{job_id}/preview`
- `/dashboard`
- `/billing`
- `/voices`
- `/account`
- `/locale/{locale}` or equivalent locale-aware routing strategy
- `/legal`
- `/legal/terms`
- `/legal/privacy`
- `/legal/acceptable-use`
- `/legal/voice-cloning`
- `/legal/copyright`

For implementation simplicity, the workspace may also be a single-page app route like:

- `/jobs/{job_id}`

with internal tabs.

## 11. Recommended Mobile vs Desktop Hierarchy

## 11.1 Desktop

Recommended:

- top nav
- tabbed workspace
- waveform and side panels visible together
- layouts that tolerate label expansion in localized UI

## 11.2 Mobile

Recommended:

- simplified top nav
- job workspace as stacked sections
- speaker review tools may need reduced functionality or limited support
- careful handling of longer localized labels and transcript wrapping

Important recommendation:

- treat desktop as the primary environment for Studio Control
- mobile can support Instant Dub and basic review, but should not be the primary place for heavy speaker editing or Segment Workbench use in V1

## 12. Content and Trust Architecture

The sitemap should also support trust-building pages and messaging.

Users should be able to reach:

- pricing explanation
- payment explanation
- retention explanation
- voice cloning policy
- UI language controls

without hunting through the UI.

These items are especially important because the product handles:

- user-uploaded media
- payment
- optional synthetic voice cloning

## 13. Recommended Next Deliverables

The next good design artifacts are:

1. Low-fidelity wireframes for:
   - Home
   - Upload
   - Job Workspace Overview
   - Speakers
   - Segment Workbench
   - Preview & Export
2. Page state matrix by route
3. Multilingual UI and localization requirements matrix
4. UI components inventory
5. Pricing and payment rules specification
