# Logs page and log line links

Commit `b1df106`: "Add a Logs page and link findings to their log lines"

## Why

The dashboard showed anomalies, predictions and recommendations, but you could not see which log line each one came from. Now you can open the exact line behind a finding and check it yourself.

## What you see in the app

### The Logs page

A new **Logs** entry in the left sidebar lists every log row in the current replay, in time order, with its line number.

| Feature | What it does |
|---|---|
| Red bar and shading | The line is cited as evidence |
| Faint red bar | The line is in a flagged session but is not cited |
| **Anomaly**, **Prediction**, **Action** tags | What cites the line |
| `×N` | The row stands for N repeats of a message |
| Click a row | Shows its session, resource and every finding that cites it |
| Filters | All lines, cited lines, flagged sessions, or only the current playback time |
| Search | Matches text, session, resource or line number such as `L123` |

Long replays are split into pages of 200 rows.

### Links from other pages

Clicking a link opens the Logs page and highlights that line.

| Page | Link |
|---|---|
| Recommendations | Each action lists its log lines |
| Predictions | Each evidence message has its line (up to 3 per card) |

A later commit, `efae03c`, changed two links that `b1df106` had added. Incident timeline entries now open the Overview event stream, and "Sessions to review" opens the Explainability page.

## How it works

Every line has a reference made of the dataset, session and line number:

```
BGL:2005-11-17 01:00:00:L4214361
```

Anomaly and incident evidence already used these references. The Logs page builds the same string for each row and matches the two, so a link always means the same line.

## Changes to the code

| File | Change |
|---|---|
| `frontend/src/Logs.jsx` (new) | The Logs page and the line link buttons |
| `frontend/src/logRefs.js` (new) | Builds references and collects what cites each line |
| `frontend/src/Logs.css` (new) | Styling |
| `frontend/src/App.jsx` | Adds the sidebar entry and the links |
| `logpulse/schemas.py` | Predictions have a new `evidence_refs` field |
| `logpulse/agents/prediction.py` | Records the line behind each evidence message |
| `logpulse/agents/recommendation.py` | Cites the lines that matched the rule |
| `logpulse/upload.py` | Keeps each line's real position in the uploaded file |
| `web_api.py` | Returns the raw text of uploaded lines |

No model was retrained and no scoring changed.

## Changes in behaviour

- **Recommendation evidence:** an action now cites up to 5 lines that triggered its rule. Before, it cited the incident's top 5 evidence lines. If no line matches a rule, the top lines are still used.
- **Upload line numbers:** blank lines are now counted, so the numbers match your file.

## What "raw log" means

| Source | What the page shows |
|---|---|
| Uploaded or pasted logs | The exact text of each line that could be parsed |
| Built-in replays | Timestamp, level, component and message, rebuilt from stored fields |

The built-in replays do not include the original Loghub files. This means:

- Messages are cut at 240 characters.
- In BGL, Hadoop and OpenStack, repeated messages are grouped. Only the first line number is kept.

## Limits

- Anomaly detection scores a whole **session**, not a single line. A cited line is one that contributed to the score or matched a rule. It is not proof of the cause.
- BGL has no prediction links because its forecast did not beat its baseline and is not rated.
- Lines cited only by a **Low** prediction can be opened from the card, but are not marked as evidence.

## How it was checked

- Python tests: 15 passed, 1 skipped.
- Every cited reference matched a line in all 11 built-in scenarios and in one test upload with blank lines.
- At `b1df106`, links from Recommendations, Predictions, Incidents and Overview were clicked in headless Chrome, with no page errors.
- The frontend builds. The JavaScript lint did not run, because its tool would not load on the development machine.

## Added later: HDFS event definitions

For HDFS, the Logs page also explains each event type (`E1` to `E30`):

- An **Event guide** lists each event's meaning, how often healthy training blocks logged it, and how often it appears in the replay.
- Each line is tagged with its event, and a **Problem events** filter shows only failures and warnings.

| Kind | Events |
|---|---|
| Failure | E7, E8, E10, E12, E14, E17, E20, E29 |
| Warning | E1, E13, E15, E19, E24, E27, E28 |
| Common error (often logged by healthy blocks) | E4 |
| Normal | All others |

The templates come from Loghub. The kinds and meanings are our own reading of them, in `frontend/src/hdfsEvents.js`. They do not change any score.

## Try it

1. Restart the backend and refresh the browser.
2. Choose **HDFS** and open **Predictions**.
3. Click a line link such as `L8838804`.
4. The Logs page opens on that line, showing the incident, prediction and actions that use it.
