# Issue tracker: Beads

Specs and tickets live in Beads on this computer. Use the `bd` CLI. It also works from a worktree.
Ids look like `spor-a3f`, and children of an epic look like `spor-a3f.2`.

The GitHub repository is public. Do not run `bd dolt push`, add a Dolt remote, or open GitHub
issues or pull requests unless the user asks.

## Conventions

- **Create a spec**: `bd create --type epic --title "..." --body-file -`, with the body on stdin.
- **Create a ticket**: `bd create --type task --title "..." --body-file -`. Use `--type bug` or
  `--type feature` where they fit.
  - `--parent <epic-id>` makes it a child of a spec. Children inherit the parent's labels. When the
    parent carries a triage label, add `--no-inherit-labels`.
  - `--deps blocked-by:<id>` records a blocker. Create the blocker first.
- **Read a ticket, with its comments**: `bd show <id>`.
- **List tickets**: `bd list --status open --limit 0`. Add `--json` for machine-readable output.
- **Find unblocked work**: `bd ready`.
- **Comment**: `bd comment <id> --stdin`.
- **Add or remove a label**: `bd update <id> --add-label foo --remove-label bar`.
- **Claim**: `bd update <id> --claim`.
- **Close**: `bd close <id> --reason "..."`.

Do not use `bd edit`. It opens an interactive editor.

## Pull requests in triage

**Triage external PRs: no.**

## When a skill says "publish to the issue tracker"

Create a bead: an epic for a spec, or a child of that epic for each of its tickets.

## When a skill says "fetch the relevant ticket"

Run `bd show <id>`.
