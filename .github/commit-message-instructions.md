# RB-DMX1 Art-Net Bridge commit messages and PR titles

Follow [AGENTS.md](../AGENTS.md) for authorization, staged changes and validation.
These writing guidelines grant no permission to modify Git or GitHub.

Generate a commit message only for approved changes in the staged diff. If the
index contains no changes, say so and stop. Never infer a message from unstaged
edits or untracked files.

Use a dedicated working branch created from `main`. Verify the current branch
before an authorized commit and the explicit destination ref before an authorized
push. Never commit on `main` or push directly to remote `main`. All changes reach
`main` through a pull request targeting it.

## Commit titles

Write in English and use this format.

```text
:<icon>: <type>(<scope>): <imperative outcome>
```

- Limit the entire commit title to 80 characters, including the shortcode and spaces.
- Use exactly one icon, its matching lower-case type and one concise lower-case scope.
- Start the summary with a lower-case imperative verb and omit the final period.
- Describe what the change accomplishes. Leave file lists out of the title.

### Type and icon

Choose the single row that best describes the primary outcome.

| Shortcode | Type | Primary outcome |
| --- | --- | --- |
| `:sparkles:` | `feat` | Add a capability or user-visible behavior |
| `:bug:` | `fix` | Correct faulty behavior |
| `:recycle:` | `refactor` | Restructure code while preserving behavior |
| `:zap:` | `perf` | Improve performance or resource use |
| `:test_tube:` | `test` | Add or improve test coverage |
| `:memo:` | `docs` | Change documentation |
| `:package:` | `build` | Change packaging or dependency resolution |
| `:gear:` | `ci` | Change automated checks or release workflows |
| `:wrench:` | `chore` | Perform other maintenance |

### Scope

Prefer the capability directly affected by the change.

| Scope | Responsibility |
| --- | --- |
| `artnet` | ArtDmx parsing, packet validation and universe selection |
| `bridge` | UDP reception, frame timing, blackouts and recovery |
| `device` | USB discovery, HIDAPI reads and writes, device cleanup |
| `handshake` | Startup messages, challenges, responses and acknowledgements |
| `protocol` | DMX channel encoding, HID report layout and padding |
| `cli` | Command-line options, diagnostics and exit codes |
| `api` | Public Python imports and calling conventions |

For scaffolding or changes that span capabilities, use `foundation`, `docs`,
`tests`, `deps`, `ci`, `tooling` or `packaging` as appropriate. For example, use
`test(artnet)` for a packet validation case and `test(tests)` for a shared fixture
that affects the whole suite.

## Commit bodies and footers

Omit the body for a small, self-explanatory change. Otherwise leave a blank line
after the title and use these sections in order.

```text
Why:
<motivation>

Changes:
- <material effect>
```

Add relevant footers after a blank line. Omit any that do not apply.

- Use `Refs: #<number>` for a related GitHub issue. Use `Fixes: #<number>` only
  when the change resolves it. Use a full issue URL for another repository.
- Use `Refs: <milestone>` only for an existing project milestone that covers the
  change. A reference alone says nothing about acceptance criteria.
- Use `BREAKING CHANGE: <impact and migration>` when an existing contract changes
  incompatibly, including CLI behavior or the public Python API.

## Accuracy and privacy

- Never invent motivation, effects, verification results or issue identifiers.
  Never carry over identifiers from another project.
- Report only checks run on the relevant revision. Distinguish local Windows,
  WSL and Docker runs from static workflow checks and GitHub-hosted CI.
- State which parts were simulated. A UDP loopback test can use a simulated
  device. A real USB write alone does not verify the physical DMX signal.
- Keep secrets, personal data, device serial numbers, host-specific USB paths
  and raw diagnostic captures out of commit messages and pull requests.

## Pull request titles

Apply the same English title format, type and icon pairing, single scope and
imperative summary to every PR title, including drafts and title updates.
The 80-character limit applies only to commits.

Describe the complete current change relative to the PR's base branch. The
latest commit and the local staging area do not determine the PR title.
Follow the [pull request template](pull_request_template.md) for the description.
The commit body and footer format applies only to commits.

## Header examples

These examples illustrate the format and make no claims about completed work.

```text
:sparkles: feat(cli): add a command to list connected interfaces
:bug: fix(bridge): resume output after an Art-Net timeout
:test_tube: test(handshake): reject truncated startup replies
:memo: docs(device): explain USB permissions on Linux
:package: build(packaging): include test fixtures in the source archive
:gear: ci(ci): verify release tags against the package version
```
