# Triage labels

Five canonical labels route work through the agent workflow:

| Label | Meaning | Agent action |
|-------|---------|--------------|
| `needs-triage` | Work not yet analyzed | Inspect and label `needs-info` or `ready-for-agent` |
| `needs-info` | Blocked waiting for user input | Report to user; hold pending feedback |
| `ready-for-agent` | Clear, actionable work | Agent picks it up and implements |
| `ready-for-human` | Work needing human review or decision | Report to user; await human judgment |
| `wontfix` | Explicitly deprioritized | Ignore (agent and human both skip) |

These labels are the defaults. If your tracker already uses different names, edit this file to record the mapping.
