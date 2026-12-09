# Agent description warning: trimmed 883 agent descriptions

Summary: Trimmed user-level agent descriptions from ~195k to ~40k chars to clear the 15k-token warning; originals backed up.

Note: written by hand because the `ak` CLI is not installed in this environment (`ak journal create` failed with "command not found").

## What happened
Claude Code warned that agent descriptions exceeded the 15.0k-token limit (about 57k tokens). The agents live in the user-level folder `C:\Users\PC2\.claude\agents` (883 files), not in the project. Each description was a multi-sentence paragraph, about 195k characters in total.

## Root cause
Full-length `description:` frontmatter across all 883 agent files.

## Changes
- Backed up the original agents to `C:\Users\PC2\.claude\backups\agents-2026-12-09`.
- Rewrote each `description:` to its first sentence, stripping the leading "Use this agent when..." phrase, capped at 50 characters at a word boundary. Descriptions are written as double-quoted YAML strings.
- Bodies, `name:` and `tools:` lines are unchanged. The body check passed for all 883 files, and every frontmatter block is well-formed.
- The total description size is now 39,937 characters, about 12k tokens.

## Decision
The 50-character cap was chosen to keep the total under a 40k-character target. Agent routing now relies on shorter descriptions, so vague matches are possible. Restore from the backup if routing quality suffers.

## Next steps
- Restart the session so the agent list reloads and the warning clears.
- Check whether routing to the trimmed agents still works in practice.
