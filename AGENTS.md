# Agent & Contributor Guidelines

## Scope & Principles

- Base reference is upstream Lucas Chess **R6.2.4** (`9b1c1d073423f67e5f99c439918913d4f32caa5c`).
- Preserve original Lucas Chess functionality as a selectable alternative. Legacy profiles missing custom keys must continue to work with default behavior.
- Avoid unnecessary refactoring, speculative abstractions, or unrelated changes to upstream modules.
- Preserve the upstream GNU GPL license (`LICENSE`) and original author attributions.

## Branching Model

- `main`: stable, validated releases only.
- `develop`: validated development integration branch.
- `feature/<name>`: active feature work (e.g., `feature/serious-blunders`).
- `upstream`: read-only remote pointing to `https://github.com/lukasmonk/lucaschessR6.git`.

Do not merge feature branches into `develop` or `main` until Windows validation is complete.

## Security & Data Isolation

- **Never commit** `UserData/`, personal chess games, opening repertoires (`.opk`), training progress, local configurations, audit logs (`serious-blunders.jsonl`), credentials, personal filesystem paths, or corporate/work-related files.
- Keep local runtime artifacts (`.venv/`, `bin/OS/darwin/`, `__pycache__/`, `*.log`) excluded via `.gitignore`.
- Always test with an isolated, disposable `UserData/` directory. Never modify an existing production or portable installation in place.

## Cross-Platform Rules

- Development and unit testing happen on macOS (`darwin` / `arm64`); builds, GUI integration testing, and real training happen on Windows (`win32` / `x86_64`).
- Guard Windows-only APIs (such as `subprocess.CREATE_NO_WINDOW`) so unit tests and non-Windows environments remain functional.
- Resolve user data paths through `configuration.paths.folder_userdata()` rather than hardcoded relative paths.

## Verification Before Committing

1. Run `git diff --check` and inspect `git status` to verify no personal or local files are staged.
2. Run the automated policy and fixture tests (`test_policy.py`, `test_tactical_swing.py`).
3. When touching engine confirmation logic, run `test_tactical_swing.py --real` with Stockfish 19 and record any evaluation variance.
4. Keep all code comments, commit messages, and documentation in English.
