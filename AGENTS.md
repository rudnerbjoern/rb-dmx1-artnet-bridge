# RB-DMX1 Art-Net Bridge

## Git and GitHub

- Follow the [commit message and PR title guide](.github/commit-message-instructions.md).
  A request for wording alone does not authorize Git or GitHub changes.
- Preserve the user's staging choices. Review the staged diff before an
  authorized commit. If it contains changes outside the approved scope, stop
  and clarify instead of modifying the index or committing unrelated work.
- Verify the working branch before committing and the explicit destination ref
  before pushing. Use a dedicated branch based on `main`. Never commit on
  `main` or push to remote `main`. Merge changes through a PR targeting `main`.

## Validation

Use the [local CI checks](README.md#run-the-ci-checks-locally) for code changes.
For documentation changes, check the affected links and examples. Keep
[hardware tests](README.md#optional-hardware-tests) opt-in. Report which checks
ran and identify any parts that were simulated or remain unverified.
