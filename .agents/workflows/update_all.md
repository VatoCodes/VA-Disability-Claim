---
description: Automatically sync project documentation (progress, findings, task_plan, future_ideas) based on recent work.
---

This workflow ensures that even after a complex feature implementation, all project-level documentation remains accurate and up-to-date.

1. **Scan the Codebase**
   - Identify all files created or modified since the last documentation update.
   - Run tests to gather the latest verification statistics (pass/fail counts).

2. **Update progress.md**
   - Add a new timestamped entry under "What was done".
   - Update the "Tests" section with the latest `pytest` output counts.
   - Sync the "Results" section to reflect the current state of the pipeline.

3. **Update findings.md**
   - Incorporate any new research, discoveries, or technical decisions made during the sprint.
   - Update the "Constraints" section if new blockers were identified.

4. **Update task_plan.md**
   - Move completed items to the `[x]` checked state.
   - Refresh the "Next Steps" list based on the latest project direction.

5. **Update future_ideas.md**
   - Mark implemented ideas as `~~Idea Name~~ ✅ DONE (YYYY-MM-DD)`.
   - Add any new long-term brainstorm items discovered during development.

6. **Validate gemini.md**
   - Ensure the data schema matches the final implementation (Step Id logic).

// turbo
7. **Commit documentation changes**
   - Run `git add progress.md findings.md task_plan.md future_ideas.md gemini.md`
   - Run `git commit -m "docs: sync project documentation"`
