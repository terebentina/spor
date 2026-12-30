# Triage labels

The skills speak in terms of five canonical triage roles. Each one is a Beads label with the same name.

| Label             | Meaning                                  |
| ----------------- | ---------------------------------------- |
| `needs-triage`    | Maintainer needs to evaluate this issue  |
| `needs-info`      | Waiting on reporter for more information |
| `ready-for-agent` | Fully specified, ready for an AFK agent  |
| `ready-for-human` | Requires human implementation            |
| `wontfix`         | Maintainers will not implement it        |

The two category roles are Beads issue types, not labels: `bug` is type `bug`, and `enhancement` is
type `feature`. Leave a `task` or `epic` as it is.

- **Change role**: remove the old label in the same command, for example
  `bd update <id> --remove-label needs-triage --add-label ready-for-agent`.
- **Find beads that were never triaged**: exclude the five roles instead of using `--no-labels`,
  because other labels are not triage roles:
  `bd list --status open --limit 0 --sort created --reverse --exclude-label needs-triage,needs-info,ready-for-agent,ready-for-human,wontfix`
- **`wontfix`**: add the label, then run `bd close <id> --reason "..."`.
