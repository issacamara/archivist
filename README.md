# Archivist

Archivist project generated from the software factory template

## Project status

This project starts with factory instructions and GitHub record templates. Its selected deployment target is **gcp** for both development and production. Architecture approval determines the stack, real CI, deployment, verification and rollback.

## Factory source

The factory revision is `a0b00b49b3438a60741c8563c424a0982c2e6a67`. The agents, skills, operating guide and artifact templates are included in this project. Codex subagent roles are registered in `.codex/config.toml`; trust the project in Codex, then ask it to delegate to a named role such as `sf-intake-agent`. Claude Code loads the same instructions through `CLAUDE.md` and offers the roles as subagents from `.claude/agents/`. A revision of UNSET requires regeneration with the actual source commit before setup is complete. Update the included files through a reviewed change when adopting a newer factory revision.

## Project layout

Create real artifacts when needed under docs/intake, docs/requirements, docs/ux, docs/architecture/decisions, docs/architecture/contracts, docs/architecture/diagrams and docs/planning. Add src and tests when implementing the approved stack. Required UML sources use PlantUML .puml files.

The selected deploy guidance is in deploy/gcp/README.md. GitHub issue, PR and workflow guidance is under .github. Linked GitHub records carry approvals, planning and delivery evidence.
