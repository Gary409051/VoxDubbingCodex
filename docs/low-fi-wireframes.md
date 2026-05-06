# VoxDubbing Low-Fidelity Wireframes

## 1. Purpose

These wireframes translate the product specs into low-fidelity page structures we can critique before visual design or implementation.

This first pass covers the most important screens:

1. Home
2. Upload / New Job
3. Job Workspace Overview
4. Speakers
5. Script / Segmentation Review
6. Segment Workbench
7. Preview & Export

The goal here is not visual polish. The goal is to make sure:

- hierarchy is clear
- the workflow feels coherent
- the advanced controls do not overwhelm the default flow
- multilingual UI is supported from the beginning

---

## 2. Shared Layout Rules

### Desktop layout model

- top navigation stays simple
- job workspace uses tabbed navigation
- main working area is center-left
- supporting summary/actions live on the right
- labels and buttons must tolerate localized text expansion

### Mobile layout model

- stack sections vertically
- reduce side panels
- Studio Control becomes simplified
- Segment Workbench is desktop-first in V1

### Repeated UI elements

- top nav
- job status rail
- right-side summary panel
- sticky primary CTA where helpful
- global UI language switcher

---

## 3. Screen 1: Home

### Purpose

- explain value quickly
- reassure users they can preview before paying
- lead directly to upload

### Main content blocks

- top nav
- hero
- upload CTA
- how it works
- mode comparison
- pricing summary
- trust/retention note
- footer/legal

### Wireframe

```text
+----------------------------------------------------------------------------------+
| LOGO       UI: [English v]       Pricing      Sign In                    Upload   |
+----------------------------------------------------------------------------------+
|                                                                                  |
|   Dub your videos into another language                                          |
|   Preview first. Pay only to unlock the full result.                             |
|                                                                                  |
|   [ Upload Video ]     No account required for standard dubbing                  |
|                                                                                  |
|   Supports: Instant Dub / Studio Control / Voice Cloning                         |
|                                                                                  |
+----------------------------------------------------------------------------------+
| How it works                                                                     |
|                                                                                  |
|   1. Upload video     2. Review preview     3. Pay and download                  |
+----------------------------------------------------------------------------------+
| Choose your workflow                                                             |
|                                                                                  |
|   [ Instant Dub ]              [ Studio Control ]                                |
|   Fast, automatic              Speaker review, selective dubbing, cloning        |
+----------------------------------------------------------------------------------+
| Pricing summary                                                                  |
|                                                                                  |
|   Pay-as-you-go        Optional credits        Voice cloning costs extra         |
+----------------------------------------------------------------------------------+
| Trust and retention                                                              |
|                                                                                  |
|   Standard job data is deleted after 24 hours                                    |
|   Saved cloned voices remain until you delete them                               |
+----------------------------------------------------------------------------------+
| Terms    Privacy    Voice Cloning Policy    Copyright Notice                     |
+----------------------------------------------------------------------------------+
```

### Notes

- This page should feel direct, not salesy
- The upload CTA should dominate
- The “preview before payment” promise should be above the fold
- UI language switcher should be visible here, separate from dubbing language choices

---

## 4. Screen 2: Upload / New Job

### Purpose

- collect the minimum required inputs
- show pricing expectations early
- let users choose between Instant Dub and Studio Control

### Main content blocks

- upload area
- language selectors
- mode selector
- optional advanced scope
- estimate panel

### Wireframe

```text
+----------------------------------------------------------------------------------+
| LOGO       UI: [English v]                       Pricing     Sign In             |
+----------------------------------------------------------------------------------+
| New Dubbing Job                                                                  |
+---------------------------------------------------+------------------------------+
|                                                   | Job Summary                  |
|   [ Drag video here ]                             |                              |
|   or [ Browse Files ]                             | Estimated dubbed duration    |
|                                                   | 00:45                        |
| Supported formats: mp4, mov, mkv                  |                              |
|                                                   | Estimated cost               |
| Source language: [ Auto-detect v ]                | $X.XX                        |
| Target language: [ Chinese v ]                    |                              |
|                                                   | Mode                         |
| Workflow mode:                                    | Studio Control               |
|   ( ) Instant Dub                                 |                              |
|   (x) Studio Control                              | Retention                    |
|                                                   | 24-hour temporary storage    |
| [ ] Dub only selected parts later                 |                              |
|                                                   | Cloning note                 |
|                                                   | Clone now or later in        |
|                                                   | Studio Control               |
|                                                   |                              |
|                                 [ Start Dubbing ] |                              |
+---------------------------------------------------+------------------------------+
```

### Notes

- Keep this screen lean
- Do not ask speaker-specific questions yet
- The estimate panel should reduce pricing anxiety early
- UI language should not be confused with source or target media languages

---

## 5. Screen 3: Job Workspace Overview

### Purpose

- orient users in the job
- show progress
- make the next action obvious

### Main content blocks

- job header
- progress rail
- media preview
- current step
- right summary panel

### Wireframe

```text
+----------------------------------------------------------------------------------+
| LOGO  UI:[English v] Job: Driving Exam Clip  Overview | Speakers | Script | ...  |
+----------------------------------------------------------------------------------+
| Progress: Upload -> Audio -> Speakers -> Translation -> Voices -> Preview        |
|                           [current: Speaker analysis complete]                    |
+---------------------------------------------------+------------------------------+
| Video / waveform preview                           | Job Summary                  |
|                                                   |                              |
|   [ video thumbnail / waveform ]                  | Target language: Chinese     |
|                                                   | Mode: Studio Control         |
|                                                   | Dubbed duration: 00:45       |
|                                                   | Estimated charge: $X.XX      |
|                                                   |                              |
|                                                   | Storage countdown            |
|                                                   | 23h 18m remaining            |
|                                                   |                              |
|                                                   | Next action                  |
|                                                   | Review speakers              |
+---------------------------------------------------+------------------------------+
| Current status                                                                     |
|                                                                                   |
| We found 3 speakers. Please confirm or adjust before we continue.                |
|                                                                                   |
| [ Review Speakers ]                                              [ Back ]        |
+----------------------------------------------------------------------------------+
```

### Notes

- The workspace should always tell the user what happens next
- This is also where we can show “auto mode” versus “review required”
- Tabs and summary labels need room for longer localized strings

---

## 6. Screen 4: Speakers

### Purpose

- let users confirm speaker structure
- assign voices
- choose clone sources

### Main content blocks

- waveform review
- speaker list/cards
- speaker tools
- right summary/actions

### Wireframe

```text
+----------------------------------------------------------------------------------+
| LOGO  UI:[English v] Job Workspace    Overview | Speakers | Script | Segments     |
+----------------------------------------------------------------------------------+
| Progress: Upload -> Audio -> Speakers -> Translation -> Voices -> Preview        |
+--------------------------------------------------------------+-------------------+
| Waveform / speaker timeline                                   | Review Summary    |
|                                                              |                   |
| [ colored speaker bands across timeline ]                    | Speaker count: 3  |
| [ zoom ] [ pan ] [ playhead ]                                | Changes pending   |
|                                                              | Yes               |
|                                                              |                   |
|                                                              | Voice cloning     |
|                                                              | Available in this |
|                                                              | job               |
+--------------------------------------------+-----------------+-------------------+
| Speaker A                                   | Speaker B      | Actions           |
| Label: [ Driver            ]                | Label: [...]   |                   |
| Sample region: 00:02 - 00:08               | Sample...      | [ Apply & Refresh]|
| Voice: Auto-cast                            | Voice...       | [ Continue ]      |
| [ Change Voice ] [ Clone ]                  | [ Change ] ... |                   |
| Clone source:                               |                | [ Undo changes ]  |
| (x) Use source speaker audio                |                |                   |
| ( ) Upload sample                           |                |                   |
| ( ) Record sample                           |                |                   |
+--------------------------------------------+-----------------+-------------------+
| Speaker C                                                                           |
| Label: [ Announcer ]    [ Mark as system voice ]                                    |
| Voice: Auto-cast     [ Change Voice ] [ Clone ]                                     |
+--------------------------------------------------------------------------------------+
```

### Notes

- This page should be strong enough to support both quick confirmation and deeper editing
- Clone choices should live near each speaker, not in a separate detached admin flow
- Speaker tools should support multiline labels and mixed-language speaker names safely

---

## 7. Screen 5: Script / Segmentation Review

### Purpose

- review transcript, translation, and dubbing scope
- allow split/merge of optimized dubbing segments
- keep the user close to the actual dialogue units

### Main content blocks

- transcript list
- segment list
- scope controls
- quick actions

### Wireframe

```text
+----------------------------------------------------------------------------------+
| LOGO  UI:[English v] Job Workspace    Overview | Speakers | Script | Segments     |
+----------------------------------------------------------------------------------+
| Controls: [ Dub all ] [ Keep selected original ] [ Split ] [ Merge ]             |
+-----------------------------------------------+----------------------------------+
| Transcript / segment list                     | Segment Inspector                |
|                                               |                                  |
| [#1] Speaker A   00:00-00:02                  | Selected segment: #4             |
| Source: 考试结束。                              | Speaker: Driver                  |
| Translation: The exam is over.                | Duration: 2.4s                   |
| Status: Dub                                   |                                  |
|                                               | Source text                      |
| [#2] Speaker A   00:02-00:05                  | 你知道吗，考官，我这是第六次考试了。 |
| Source: 耶------！过了，终于过了。              |                                  |
| Translation: Yay! I passed...                 | Translation                      |
| Status: Dub                                   | You know, examiner...            |
|                                               |                                  |
| [#3] Speaker A   00:05-00:09                  | Scope                            |
| Source: 你知道吗，考官...                      | (x) Dub this                     |
| Translation: ...                              | ( ) Keep original                |
|                                               |                                  |
| [#4] Speaker C   00:31-00:35                  | Segment actions                  |
| Source: 请回中心打印成绩单...                    | [ Split ] [ Merge with next ]    |
| Translation: Please return...                 | [ Open Segment Workbench ]       |
+-----------------------------------------------+----------------------------------+
```

### Notes

- This is where the product starts to feel like a real dubbing editor
- Segment Workbench should open from here or from Preview
- The optimized dubbing segment is the base unit everywhere on this screen
- This screen must render CJK and Latin transcript content comfortably side by side

---

## 8. Screen 6: Segment Workbench

### Purpose

- let users repair only the segments that need extra care
- support iteration without turning the whole workflow into a segment-by-segment marathon

### Main content blocks

- segment browser
- selected segment detail
- editable transcript/translation
- voice/TTS controls
- regeneration and comparison

### Wireframe

```text
+----------------------------------------------------------------------------------+
| LOGO  UI:[English v] Job Workspace    Overview | Speakers | Script | Segments     |
+----------------------------------------------------------------------------------+
| Segment Workbench                                                            #4  |
+-------------------------------+----------------------------------+---------------+
| Segment list                  | Current version                  | Actions       |
|                               |                                  |               |
| [#1] done                     | Speaker: Announcer               | [ Regenerate ]|
| [#2] done                     | Time: 00:31 - 00:35              | [ Approve ]   |
| [#3] needs review             |                                  | [ Restore ]   |
| [#4] active                   | Source transcript                |               |
| [#5] pending                  | 请回中心打印成绩单...               | [ Back to     |
|                               |                                  |   Script ]    |
|                               | Corrected transcript             |               |
|                               | [ editable field ]               |               |
|                               |                                  |               |
|                               | Translation                      |               |
|                               | [ editable field ]               |               |
|                               |                                  |               |
|                               | Voice                            |               |
|                               | [ Announcer Voice v ]            |               |
|                               |                                  |               |
|                               | TTS tags                         |               |
|                               | [ calm ] [ clear ] [ system ]    |               |
+-------------------------------+----------------------------------+---------------+
| Comparison                                                                       |
|                                                                                  |
| Previous audio version   [ Play ]                                                |
| New audio version        [ Play ]                                                |
|                                                                                  |
| Notes: this tool is for targeted fixes only                                      |
+----------------------------------------------------------------------------------+
```

### Notes

- This screen must feel powerful but contained
- We should resist the urge to cram too many toggles here
- The most important behavior is: edit -> regenerate -> compare -> approve
- Multilingual transcript and translation fields should not assume Latin word spacing

---

## 9. Screen 7: Preview & Export

### Purpose

- present the watermarked preview
- show final pricing clearly
- let user unlock or use credits

### Main content blocks

- preview player
- original player
- payment summary
- unlock/export actions

### Wireframe

```text
+----------------------------------------------------------------------------------+
| LOGO  UI:[English v] Job Workspace    Overview | Speakers | Script | Preview      |
+----------------------------------------------------------------------------------+
+---------------------------------------------------+------------------------------+
| Preview                                            | Payment Summary              |
|                                                   |                              |
| Dubbed preview (watermarked)                      | Dubbed duration: 00:45       |
| [ player ]                                        | Standard dubbing: $X.XX      |
|                                                   | Voice cloning: $Y.YY         |
| Original sample                                   | Credits applied: -$Z.ZZ      |
| [ player ]                                        | Remaining due: $N.NN         |
|                                                   |                              |
| [ A/B Compare ]                                   | [ Unlock Full Dub ]          |
|                                                   |                              |
| Quality notes                                     | Payment via Stripe Checkout  |
| - Speaker review complete                         |                              |
| - 2 segments manually refined                     |                              |
+---------------------------------------------------+------------------------------+
| After payment                                                                       |
| Full result unlocks here. Watermark removed. Download becomes available.           |
+------------------------------------------------------------------------------------+
```

### Notes

- This is the trust hinge of the whole product
- The preview should feel real enough that payment feels fair
- The summary should explain what the user is paying for, not just show a number
- Pricing, durations, and labels should be localized to the selected UI language

---

## 10. Recommended First Review Questions

When we critique these wireframes, the key questions should be:

1. Does Studio Control feel powerful or overwhelming?
2. Is Segment Workbench clearly an exception tool, not the main path?
3. Are cloning choices clear enough at the speaker level?
4. Does the Script screen carry too much responsibility?
5. Is the payment screen calm and trustworthy?
6. Do the layouts still work when labels become much longer in other languages?

---

## 11. Recommended Next Deliverables

After this low-fi pass, the next useful artifacts are:

1. Annotated wireframes with interaction notes
2. Component inventory
3. High-priority user stories per screen
4. Mid-fidelity visual layout
