# CLIENT NAME: {{STYLE}} videos

**Load the `video-production` skill and its style module `references/styles/{{STYLE}}.md` before any work in this folder, and `video-plan` to plan a new video.** This file holds only what is specific to this client. The client's files in `brief/` are the source of truth for story, characters and editing. Where this file and the skills disagree, this file wins.

Read `video-N/PROJECT_STATE.json` at the start of every session and after any context compaction — never regenerate shots listed in `approved_stills` or `approved_clips`.

## Plans

Each video's brief, voiceover timing, sheets list and shots are in `video-N/PLAN.md` (`PLAN.pdf` is printed from it). Client-wide rules that hold for every video go in Decisions below.

## Look

One paragraph: the render style and the light, as the approved sheets and hero stills show them.

## Characters

| Character | Sheet | Locks (demographics, age, before/after arc, what must never drift) |
|---|---|---|

## Environments

Every place is a pair: the main sheet and its reverse (made from the main one), both approved before any still there.

| Location | Sheets (main + reverse) | Hero still (look reference) | Blocking (who is where, by landmark) | Light (key object, rim, what stays dark) | Shots |
|---|---|---|---|---|---|

## Props

| Prop | Sheet or description | Shots |
|---|---|---|

## Decisions

Choices the user or client made that override the skills' defaults. Date each one, and say who made it (user, client, agent). Client notes are saved verbatim in `brief/feedback/<date>/` first (`plan.py feedback`).

- YYYY-MM-DD (user): e.g. sung ads: hook-1 take trimmed by S s at the head (`song_trim` in PROJECT_STATE.json); hooks 2/3 cloned from hook-1 with `fc_hooks.py clone`.

## Videos

| Video | Folder | Style | Status |
|---|---|---|---|
| 1 | `video-1/` | `{{STYLE}}` | planning |
