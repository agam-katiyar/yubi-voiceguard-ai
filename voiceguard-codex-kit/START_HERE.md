# Codex starter kit (not an implemented application)

Extract to a new folder, open the folder in Codex or VS Code, and send the contents of BUILD_PROMPT.md. For CLI, install with `npm install -g @openai/codex` (Node/npm required) and sign in using `codex login`. In the project folder initialize Git with `git init` if needed. Then start `codex` interactively, or run `codex exec --sandbox workspace-write "Read BUILD_PROMPT.md and execute it in this repository."`.

After the build, run a fresh Codex session with `codex exec --sandbox workspace-write "Read REVIEW_PROMPT.md and execute it in this repository."` or paste that prompt into the app. The non-interactive mode may block network installations or Docker operations. Approve only specific needed commands in an interactive session, or run them yourself; never disable all protections. Check usage limits and do not blindly repeat runs.

Review DEVELOPMENT_STATUS.md and run the project/tests yourself. Do not publish private assignment material or resume. Confirm the actual deadline and fill in missing candidate details. After the final review, manually commit and push before cutoff, obtain `git rev-parse HEAD`, and send the exact SHA separately to the coordinator. Do not make post-cutoff changes to the submitted branch.
