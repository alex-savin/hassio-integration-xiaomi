# Voice-controlled room cleaning with Google Home / Gemini

This folder shows how to clean a specific room on your Xiaomi vacuum by voice —
e.g. *"Hey Google, clean the kitchen"* — using Home Assistant scripts exposed to
Google Assistant (which is what Gemini on Google Home devices drives).

| File | What it is |
| --- | --- |
| [`scripts.yaml`](scripts.yaml) | Per-room clean scripts + a "selected room" script. |
| [`helpers.yaml`](helpers.yaml) | The dropdown helper for the "selected room" flow. |

## Why scripts (and not just "clean room X")?

Google Assistant exposes a vacuum with the standard traits (start, stop, return
to dock) but has **no concept of vacuum rooms**, and it **cannot pass free-form
arguments** to Home Assistant. So there is no native *"clean &lt;any room&gt;"*.

The workaround is to expose a **fixed script per room** (each with its own
phrase), or a single *"Clean the Selected Room"* script driven by a dropdown.
Gemini improves how flexibly your spoken phrase matches an exposed script, but it
still triggers one of these fixed scripts.

## Step 1 — Find your room segment ids

Room cleaning targets rooms by numeric **segment id**. With the robot **docked**
(room mapping isn't available mid-clean), open **Developer Tools → Template** and
render:

```jinja
{{ state_attr('vacuum.living_room', 'rooms') }}
```

You'll get something like:

```text
[{'segment_id': 16, 'name': 'Kitchen'},
 {'segment_id': 17, 'name': 'Living Room'},
 {'segment_id': 18, 'name': 'Bedroom'}]
```

(The names come from your Mi Home app room assignments.) You can also call the
add-on directly: `GET http://<add-on>:8080/device/<did>/rooms`.

The `did` is on the vacuum entity too: `{{ state_attr('vacuum.living_room', 'did') }}`.

## Step 2 — Add the scripts

Copy [`scripts.yaml`](scripts.yaml) into your `scripts.yaml` (or paste via
**Settings → Automations & Scenes → Scripts → ⋮ → Edit in YAML**). Replace the
`vacuum.living_room` entity id and the `segments:` ids with yours. For the
"selected room" flow, also add [`helpers.yaml`](helpers.yaml).

Reload scripts (**Developer Tools → YAML → Scripts**) and test one from the UI
before wiring up voice.

## Step 3 — Expose the scripts to Google Assistant

### Option A — Home Assistant Cloud (Nabu Casa) — easiest

1. **Settings → Home Assistant Cloud → Google Assistant → Manage entities.**
2. Find each `script.clean_*`, toggle **Expose**.
3. Open the entity and add **Aliases** so Gemini matches natural phrases, e.g.
   for *Clean the Kitchen*: `clean the kitchen`, `vacuum the kitchen`,
   `hoover the kitchen`.
4. Say *"Hey Google, sync my devices."*

### Option B — Manual `google_assistant` integration

In `configuration.yaml`:

```yaml
google_assistant:
  project_id: your-actions-project-id
  service_account: !include SERVICE_ACCOUNT.JSON
  report_state: true
  expose_by_default: false
  entity_config:
    script.clean_kitchen:
      name: Clean the Kitchen
      expose: true
      aliases:
        - Clean the kitchen
        - Vacuum the kitchen
    script.clean_bedroom:
      name: Clean the Bedroom
      expose: true
      aliases:
        - Clean the bedroom
    script.clean_selected_room:
      name: Clean the Selected Room
      expose: true
    input_select.vacuum_target_room:
      name: Vacuum Target Room
      expose: true
```

Exposed scripts appear in the Google Home app as **scenes** you can activate.

## Step 4 — Talk to it

Per-room scripts:

> "Hey Google, **clean the kitchen**"
> "Hey Google, **turn on Clean the Bedroom**"
> "Hey Google, **activate Clean Downstairs**"

"Selected room" flow (two utterances, or a dashboard tap to pick + one phrase):

> "Hey Google, **set Vacuum Target Room to Bedroom**"  ← only if you exposed the dropdown
> "Hey Google, **turn on Clean the Selected Room**"

### Nicer trigger phrases via a Google Home Routine

If you want a fully custom phrase, in the **Google Home app → Automations →
Add → Household Routine**: set the **starter** to *"When I say… 'clean the
kitchen'"* and the **action** to run/activate the exposed *Clean the Kitchen*
scene. Routines let you attach several spoken variants to one action.

## Notes & gotchas

- **Segment cleaning is a Roborock/`rockrobo` feature** (`app_segment_clean`).
  Some `dreame.*`/`mijia.*` MIoT-spec vacuums don't support it — there, use the
  `xiaomi.send_command` service with the model's own action instead.
- Room mapping needs a **saved/persistent map** and the robot **docked** to read
  room names; the segment ids themselves stay stable once the map is saved.
- Scripts exposed to Google are activate-only (no parameters) — that's why each
  room is its own script. Keep the alias phrases distinct to avoid mismatches.
