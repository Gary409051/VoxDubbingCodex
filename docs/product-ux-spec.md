# VoxDubbing Product UX Spec

## 1. Product Goal

VoxDubbing is a video dubbing product for users who want high-quality translated dubbing without committing to a subscription. The experience should support two very different user mindsets:

- Fast, low-friction users who want a result quickly
- Careful users who want to inspect and control speaker, segmentation, voice, and translation decisions

The product should feel:

- Fast to start
- Transparent about price
- Trustworthy before payment
- Powerful without feeling technical
- Multilingual in both workflow output and UI itself

## 2. Product Principles

1. Show value before asking for commitment
2. Do not require account creation for standard dubbing
3. Keep automation as the default path
4. Reveal advanced control only when users ask for it
5. Make pricing legible early
6. Let users preview before paying
7. Make premium features feel optional and justified
8. Design every user-facing surface for multilingual UI from the start

## 2.1 Visual Product Direction

Approved visual direction:

- studio-grade operational product
- quiet, precise, multilingual-first
- more like a professional localization desk than a creator toy

Design theme:

- VoxDubbing should feel like a professional localization studio with a fast front door and a calm finishing room

This means:

- stronger information hierarchy
- fewer generic equal-weight cards
- clearer next actions
- calmer navigation
- denser but more readable review surfaces
- better visual distinction between intake, review, and finish stages

Recommended visual system:

- restrained neutral base
- one strong accent color for primary action and active navigation
- semantic success/warning/error colors used sparingly
- multilingual-safe typography with high legibility for Latin and CJK
- compact operational controls supported by icons, chips, and summary rails

Anti-patterns to avoid:

- over-carded dashboards
- crowded top navigation with legal links competing against product actions
- bright marketing-style composition inside work surfaces
- weak visual distinction between passive information and decisive actions
- dense review tools without a stable sense of location or queue context

## 3. Product Modes

### 3.1 Instant Dub

For users who want speed and simplicity.

User provides:

- Video file
- Target language

System handles:

- Speaker detection
- Translation
- Voice casting
- Dubbing
- Sample preview generation

User flow:

1. Upload video
2. Choose target language
3. Start dubbing
4. Preview sample
5. Pay
6. Unlock full result

### 3.2 Studio Control

For users who want precision and control.

User can additionally:

- Confirm or adjust speaker structure
- Mark speaker anchor regions
- Choose which regions to dub
- Leave some parts untouched
- Select or override voices per speaker
- Use voice cloning for some or all speakers
- Review key step results during the process
- Open a segment workbench for targeted segment fixes

User flow:

1. Upload video
2. Choose target language
3. Enter Studio Control
4. Review speakers and scope
5. Review transcript and segmentation if needed
6. Review translation and voice choices
7. Use segment workbench for targeted fixes if needed
8. Generate preview sample
9. Pay
10. Unlock full result

## 4. User Types

### 4.1 Anonymous User

Allowed:

- Upload video
- Use Instant Dub
- Use full Studio Control
- Preview dubbed sample
- Pay for a single job
- Download full result after payment
- Access job for 24 hours
- Use cloned voices within the current job

Not allowed:

- Persistent saved library
- Stored credits balance
- Permanent saved cloned voices across jobs

### 4.2 Registered User

Allowed everything above, plus:

- Buy and hold credits
- Use voice cloning
- Save cloned voices until user deletes them
- Reuse voices across jobs
- View billing history
- Return to jobs more easily

## 5. Pricing Model

### 5.1 Core Model

Primary business model:

- Pay-as-you-go per dubbing job

Secondary model:

- Optional prepaid credits

Credits should:

- Offset job charges
- Be more convenient for repeat users
- Not be required for standard use

### 5.2 Pricing UX Rules

- Show estimated cost before processing begins
- Show refined cost before payment
- Show how credits apply for registered users
- If credits cover full cost, unlock without Stripe
- If credits only partially cover cost, show remaining payment clearly

### 5.3 Premium Charges

Voice cloning should be charged separately from standard dubbing.

Recommended user framing:

- Standard dubbing: charged by dubbed duration
- Voice cloning: additional per-speaker cloning charge
- Credits can be used for all charges, including voice cloning

Voice cloning sources:

- Clone from detected source speaker audio
- Clone from user-uploaded or user-recorded reference audio

## 6. End-to-End User Journey

## 6.1 Entry

Landing page should answer:

- What the product does
- Whether account is required
- How pricing works at a high level
- What makes the workflow trustworthy

Primary CTA:

- Upload video

Secondary CTAs:

- Try a sample
- See pricing
- Sign in

## 6.2 Job Creation

Inputs:

- Video upload
- UI language is independent from dubbing target language
- Source language: auto-detect by default
- Target language
- Mode selector:
  - Instant Dub
  - Studio Control

Optional advanced input:

- Dub only selected parts

System immediately shows:

- Estimated dubbing duration
- Estimated cost range
- Whether preview is included before payment

Visual behavior:

- job creation should feel like a studio intake desk, not a generic upload form
- upload must be the dominant first action
- mode choice should read as a deliberate workflow choice
- pricing, trust, retention, and account implications should live in a clear right-hand summary rail
- disclosure copy should be supportive and concise rather than legalistic in tone

## 6.4 Internationalization and Localization Requirements

The product itself must support multilingual UI, not only multilingual dubbing output.

### Core rules

- All visible UI strings must be localizable
- UI language must be separate from source language and target dubbing language
- Currency, time, duration, and date formats must be locale-aware
- UTF-8 and mixed-language text handling must be supported everywhere
- Transcript and segment screens must support mixed-language and code-switched content

### Layout rules

- Do not assume English-length labels
- Buttons, tabs, and helper text must tolerate longer translations
- Dense controls should use icons, menus, and tooltips where appropriate
- Transcript and segment panels must render CJK and Latin text equally well
- Architecture should not block future RTL support

### Recommended V1 UI locales

- English
- Simplified Chinese
- Traditional Chinese
- Japanese
- Korean

## 6.3 Processing Workspace

This becomes the main job page.

Recommended layout:

- Left: video player and waveform
- Center: active workspace
- Right: job summary and next actions

Top progress rail:

1. Upload
2. Audio prep
3. Speaker analysis
4. Translation
5. Voice generation
6. Preview ready
7. Payment
8. Export

## 7. Information Architecture

Use a single job workspace with tabs instead of a long wizard.

Recommended tabs:

### 7.1 Overview

Contains:

- Job status
- File info
- Language pair
- Mode
- Estimated or final price
- Retention countdown

### 7.2 Speakers

Contains:

- Speaker count
- Waveform speaker regions
- Speaker cards
- Voice assignment per speaker
- Voice cloning entry points
- Speaker anchor regions

### 7.3 Script

Contains:

- Source transcript
- Translated text
- Region selection for dubbing
- Keep-original markers
- Segment-level review entry points

### 7.4 Segment Workbench

Contains:

- Targeted segment review
- Per-segment transcript override
- Per-segment translation override
- Per-segment voice and TTS control tags
- Regenerate segment actions
- Approve segment action

### 7.5 Preview and Export

Contains:

- Original and dubbed preview players
- A/B toggle
- Payment summary
- Unlock action
- Final download after payment

## 8. Screen-Level UX Design

## 8.1 Landing Page

Goal:

- Get users to upload quickly
- Reduce fear about registration and pricing
- Support multilingual UI from first render

Content blocks:

- Hero with direct upload CTA
- UI language switcher in top navigation
- Three-step explanation:
  - Upload
  - Preview
  - Pay only if satisfied
- Pricing explanation
- Trust/safety notes
- Feature comparison:
  - Instant Dub
  - Studio Control

## 8.2 Upload Screen

Controls:

- File dropzone
- UI language selector in global navigation or page header
- Target language selector
- Source language auto-detect toggle
- Mode selector

Below form:

- Estimated pricing note
- Account not required note
- Voice cloning requires account note

Primary button:

- Start Dubbing

## 8.3 Overview Screen

Purpose:

- Give users confidence that the system is progressing

Show:

- Video thumbnail/player
- Progress timeline
- Current stage
- ETA range
- Mode summary
- Estimated charge

For Studio Control:

- clearly show that workflow will pause for review after initial speaker detection

## 8.4 Speaker Review Screen

Studio Control only.

This is one of the most important screens.

Main elements:

- Full-width waveform timeline
- Colored speaker bands
- Zoom and pan controls
- Speaker cards on the side

Localization note:

- Speaker tools should prefer icon-supported controls and multiline-friendly labels

Each speaker card includes:

- Speaker label
- Suggested type or profile summary
- Assigned voice
- Clone option
- Rename field

User actions:

- Confirm speaker count
- Merge speakers
- Split speaker regions
- Draw or drag one clean sample region per speaker
- Mark region as narrator/system voice if needed
- Clone from source speaker
- Upload or record reference audio for cloning

Important design choice:

- Do not expose raw JSON in product UI
- All actions should be direct manipulation or simple forms

Primary actions:

- Apply and refresh
- Continue to next step

## 8.5 Scope Control Screen

Allows selective dubbing.

Main controls:

- Dub entire video
- Dub only selected regions
- Leave selected regions original

Interaction model:

- Select ranges on waveform or transcript timeline
- Mark each range with one action

Useful presets:

- Dub everything
- Dub speech only
- Keep intro/outro original

## 8.6 Transcript and Segmentation Review Screen

Allows users to review key upstream language units before final dubbing.

Main controls:

- Review transcript
- Review corrected transcript
- Review optimized dubbing segments
- Split or merge segments in Studio Control

Design rule:

- The optimized dubbing segment is the default base unit
- Users may split or merge segments only in Studio Control
- Layout must support CJK, Latin, and mixed-language transcript rendering

Primary actions:

- Accept current segmentation
- Adjust targeted segments
- Open segment workbench

## 8.7 Voice Assignment Screen

Per speaker:

- Auto-selected voice
- Change voice
- Preview voice
- Clone voice

Voice source options:

- Auto-cast from catalog
- Choose from catalog
- Clone from detected source speaker
- Clone from uploaded or recorded sample

Clone option behavior:

- Anonymous users may use cloning for the current job
- Registered users may also save cloned voices for future jobs

Warnings:

- Not enough clean reference audio
- Overlapping/noisy source
- Clone may sound unstable

Fallback option:

- Use similar catalog voice instead

## 8.8 Translation Preferences Screen

Keep this light.

Recommended controls:

- Translation style:
  - Natural
  - Faithful
  - Shorter for timing
- Delivery style:
  - Balanced
  - More expressive
  - More restrained

Do not expose model/provider knobs here.

## 8.9 Segment Workbench Screen

Goal:

- Let users repair only the segments that need extra attention without forcing the full workflow into a segment-by-segment process

Capabilities:

- Review the optimized dubbing segment
- Override transcript correction for that segment
- Override translation for that segment
- Change speaker assignment if needed
- Change voice assignment for that segment
- Adjust TTS tone or emotion tags
- Regenerate only that segment
- Compare previous and new versions
- Approve segment and return to main workflow

Design rule:

- Segment Workbench is an advanced Studio Control tool
- It is not the primary workflow mode
- Segment fields and controls must remain usable across multilingual transcript and translation pairs

## 8.10 Preview Screen

Goal:

- Let users evaluate quality before paying

Components:

- Dubbed preview player
- Original player
- A/B comparison control
- Optional transcript view
- Quality notes summary
- Final price summary

Preview generation rule:

- If dubbed duration is 20 seconds or less:
  - Preview duration = max(6 seconds, 50 percent of dubbed duration), capped by total dubbed duration
- If dubbed duration is more than 20 seconds:
  - Preview duration = 10 seconds

Preview clip should be representative, not always the first segment.

Selection priority:

1. Contains major speaker content
2. Contains clear speech
3. Contains meaningful emotion or timing
4. Avoids silence-heavy regions

Preview protection:

- Preview sample carries visible watermarking
- Full unlocked export is watermark-free

## 8.11 Payment Screen

Goal:

- Make payment feel like unlocking a prepared result, not gambling on unknown quality

Show:

- Preview available
- Full dub prepared
- Final cost
- Credits applied if relevant
- Remaining amount
- All pricing and labels localized to UI locale

Primary button:

- Unlock Full Dub

Payment method:

- Stripe Checkout

If credits fully cover the job:

- Replace payment flow with direct unlock confirmation

## 8.12 Export Screen

After payment:

- Full dubbed video player
- Download button
- Optional download of audio-only or subtitles later
- Job expiry countdown for anonymous users

For registered users:

- Save to library
- Reuse cloned voices in future projects

## 9. Gating Rules

### 9.1 Anonymous Users

Can:

- Create jobs
- Use Instant Dub or Studio Control freely
- Preview result
- Pay once
- Access job for 24 hours
- Use voice cloning within the current job

Cannot:

- Hold credits
- Persist saved cloned voices across jobs without an account

### 9.2 Registration Gates

Require account for:

- Buying credit packs
- Persistent saved voice library
- Reusable account-level assets

### 9.3 Payment Gate

Before payment:

- Show watermarked preview only
- Show final price
- Do not allow full result playback/download

After payment:

- Unlock full playback
- Enable download

## 10. Retention and Data Lifecycle UX

Default retention:

- Job data auto-deletes after 24 hours

Exception:

- Anonymous cloned voices exist only for the current job retention window
- Registered user cloned voices remain stored until the user deletes them

UI implications:

- Show countdown in Overview and Export
- Explain retention policy before upload
- Explain permanent voice-storage policy during clone flow

Recommended messaging:

- “Standard job data is deleted after 24 hours.”
- “Saved cloned voices remain in your account until deleted.”

## 11. Edge Cases and Recovery States

### 11.1 Processing Failure

Show:

- what failed in plain language
- retry option
- whether user will be recharged

### 11.2 Review Needed

Use humane language:

- “We found 3 speakers. Please confirm or adjust before we continue.”

### 11.3 Expired Anonymous Job

Show:

- “This project has expired and its data has been deleted.”
- Upload again CTA

### 11.4 Clone Not Eligible

Show:

- “This speaker does not have enough clean reference audio for reliable cloning.”
- Suggest catalog voice fallback

## 12. Trust, Legal, and Messaging Surfaces

The product should explicitly communicate:

- Account optional for standard dubbing
- Payment required only to unlock full result
- Cloning costs extra
- Anonymous job data, including anonymous temporary clones, is deleted after 24 hours
- Registered saved cloned voices remain until the user deletes them

Required linked surfaces:

- Pricing
- Terms of service
- Privacy policy
- Acceptable use policy
- Voice cloning consent/disclosure policy
- Copyright and rights responsibility notice
- All legal and payment surfaces must also support multilingual UI

## 13. Recommended V1 Scope

Ship in V1:

- Instant Dub
- Studio Control
- Anonymous standard jobs
- Registered accounts
- Credit balance
- Speaker review
- Transcript and segmentation review
- Selective dubbing scope
- Per-speaker voice assignment from catalog
- Voice cloning gate and flow
- Segment Workbench for targeted segment refinement
- Preview before payment
- Stripe Checkout unlock
- 24-hour retention rules
- Multilingual UI architecture and localized core flows

Do not block V1 on:

- Fine-grained transcript editing
- Team collaboration
- Subscription plans
- Large enterprise asset management
- Very advanced tone knobs

## 14. Resolved Product Policies

1. Preview sample is watermarked
2. Anonymous users may freely switch between Instant Dub and Studio Control
3. Credits can be used for all charges, including voice cloning
4. Final charge is based on dubbed duration
5. Cloned voices persist until the user deletes them
6. Anonymous users may clone voices for the current job only
7. Voice cloning supports source-speaker cloning and uploaded/recorded reference cloning
8. Studio Control supports key-step review checkpoints plus targeted Segment Workbench fixes

## 15. Recommended Next Deliverables

1. User journey diagrams
2. Screen-by-screen wireframes
3. Pricing and gating rules specification
4. Data lifecycle and legal requirements spec
5. Backend product requirements for anonymous jobs, credits, payments, and cloning
