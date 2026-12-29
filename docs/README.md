# docs/

## Purpose
The project's thinking and record, beside the code: why things were built the way they were, research behind
features, briefs, presentations and plans. Most of this folder is git-ignored on purpose (only this README and
`diagram.md` are in git): it holds working notes, client-facing material and drafts that stay on the project lead's
machine.

## Structure
| Path | What it is | In git? |
|---|---|---|
| `diagram.md` | The data flow from sources to pages, as a diagram. | Yes |
| `history.md` | Every change and decision, newest at the bottom, with who asked for it and why. Search it before changing a feature. | No |
| `projects/` | Project briefs (the Canadian Completions Peer Review Platform) and the JIP well-data template. | No |
| `research/` | Research behind features (environmental layers, the BC drilling and completions benchmark). | No |
| `presentations/` | Talks about Atlas (outline and slides). | No |
| `superpowers/specs/`, `superpowers/plans/` | Designs and step-by-step plans for larger features, written before building them. | No |

## Maintenance
- Add a dated entry to `history.md` for every change worth remembering: what, who asked, why, how it was checked.
- Name new files `YYYY-MM-DD-topic.md` in the folder that fits; keep one version of a document (replace, don't copy).
- A design goes in `superpowers/specs/` and is agreed before its plan in `superpowers/plans/`; the project brief's
  process (open questions, then architecture and a phased plan, then building) is binding for the peer-review platform.
- Anything confidential (client data, the target list, business context) never goes in a tracked file.
