@AGENTS.md

In Claude Code, offer EZ's `choices` with the question tool, and wait for long `ez` commands
with `timeout: 600000`. Delegate each stage's waiting to one Agent subagent with
`model: haiku`, as «Delegate the waiting, never the reading» says.
