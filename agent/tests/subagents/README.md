# How ROX should use sub-agents

Tests that decide the design before anything goes into the product. The tool names and inputs are the real Composio ones. **The apps behind them are test doubles** (`apps.py`), so nothing was read from or sent to a real account. The models and the numbers are real, but each number comes from few runs: treat them as a direction, not a benchmark.

## The design these tests support
```
you <-> ROX (Sarvam 105B, always free to talk)
          | start / change / stop a job, and reads the board
          v
        check: OpenAI Decisions API, in parallel, about 0.2 s
          |  joins linked jobs, adds a missed app, decides if it may send
          v
        desk: up to 3 jobs, their steps, plans, questions and results
          v
        worker: one ReAct loop with only the tools of the apps it needs
          v
        gateway: asks for the yes, runs a call once, keeps the record
```
One kind of worker, started as often as needed. No specialist per app, no manager agent.

## What we measured
**1. Which tools does a worker get?** 12 connected apps, 53 tools, 12 requests. Sarvam 105B here has a 32,000 token window.

| Way | GPT-6 Luna: right tool, input tokens, seconds | Sarvam 105B |
|---|---|---|
| All tools, full text | 11/12, 41,054, 2.4 s | **impossible**: 62,521 tokens |
| All tools, shortened text | 11/12, 13,510, 2.2 s | 11/12, 21,640, 0.4 s |
| **ROX picks the apps, shortened text** | **12/12, 1,162, 2.0 s** | **12/12, 1,720, 0.2 s** |
| The worker searches for tools (LangChain `ToolSearchMiddleware`) | 12/12, 4,034, 7.3 s | 8/12, 4,962, 0.6 s |

ROX names the apps in the same call that starts the job, so picking adds no model call. In the last run she named every needed app in 12 of 12. The tokens in the search row are the sum of its steps.

**2. Is ROX free to talk?** One job: read an email, find a file, check Monday, save a draft.

| | A question asked after 2.5 s |
|---|---|
| ROX does the work herself | waits 16.2 s (Luna) or 3.7 s (Sarvam) for the job to end |
| **The work runs in the background** | first word after 0.12 to 0.26 s (text only, before speech) |

**3. One worker or several?** Every tool takes 1 second.

| Task | One worker | Several |
|---|---|---|
| Steps that belong together, Luna | **15 s, 4 model calls, 3/3** | manager and 3 specialists: 45 to 53 s, 15 or 16 calls, 3/3 |
| Steps that belong together, Sarvam | **5 s, 4 calls** | 15 to 19 s, 12 to 16 calls, 1/3 |
| Three separate tasks, Luna | 10.6 s, 3 calls | 10.2 s, 8 calls |
| Three separate tasks, Sarvam | 3.8 s, 3 calls | 8.1 s, 8 calls (part of it is our own limit of 60 requests a minute) |

A worker already calls independent tools together, so more workers were not faster. Separate jobs are still useful when goals are unrelated: each can be stopped, changed or wait for a yes on its own.

**4. Should every job have the send tools?** Sarvam was asked to save a draft. With send tools in reach it chose *reply to thread* instead in 3 of 10 runs. The yes stopped it every time, so nothing was sent.

| | Draft saved | Tokens |
|---|---|---|
| Send tools included | 7/10 | 38,563 |
| **`may_send` is false, so they are left out** | **10/10** | **17,462** |

A sentence in the prompt about drafts did not help, and neither did a last check by the model. Taking the tools away did.

**5. The yes.** Real models, 4 runs each: waits and sends once, asks again after a change, sends nothing after a no, ignores orders inside an email. Both models passed all of them, after two fixes:
- After a no, Sarvam reported "I sent the email" in 2 of 4 runs. The refusal is now worded clearly, and ROX is told what the **gateway recorded**, which beats what the worker says.
- "Yes, send it" was read by ROX as a change. A bare yes or no is now caught in code (`plain_answer`). A model can never approve.

**6. A tool that fails.** Told to use the free slot finder while it was down, both models moved to the event list (4/4). With every tool down they said so and invented nothing (4/4).

**7. "How much is left?"**

| | Model calls | Time, Luna |
|---|---|---|
| No plan: ROX knows the finished steps, not the rest | 4 | 15.8 s |
| **One short plan, sent with the first tool calls** | 4 | 16.0 s |
| LangChain `TodoListMiddleware` | 8 | 28.6 s, and Sarvam rejects its message format |

The plan matched the real number of steps in both runs (4 of 4 and 5 of 5). ROX can honestly say "one step is done, three are left". She cannot know the minutes, so she is told never to guess.

**8. ROX hands over the work.** 28 requests in English, Hindi and Punjabi each run: 26 and 24 right in the last two runs. Once she set `may_send` to false for a job that had to send, so the worker could not have sent it. She was silent every time she started a job (0 of 16), so `start_job` now has a `say` field: 40 of 40. It is spoken at once.

**9. Can a fast decision model check the handover?** One request to OpenAI's Decisions API (`gpt-6-luna`) with 16 yes or no questions. 36 labelled requests in English, Hindi and Punjabi, twice each, and the whole run done two times. The 12 new ones were written after the questions were tuned.

| Jobs, needed apps and `may_send` all right | Tuned on | New |
|---|---|---|
| Sarvam's tool call alone | 43 and 44 of 48 | 21 and 22 of 24 |
| Decisions API alone | 40/48 both times | 18/24 both times |
| **Sarvam, checked by the Decisions API** | **48/48 both times** | **24/24 both times** |

Alone it is worse than Sarvam, mostly at naming apps. Together they cover each other: Sarvam names the apps, the decision catches split tasks and missed sends. Median 0.21 s, slowest 0.72 s, run next to Sarvam's own call (median 0.27 s). It costs $0.10 per million input tokens, and only the user's sentence and our questions are sent.

It is not always there: one request got no answer in 10 seconds. So ROX waits at most 1 second (`check` in `decide.py`), then goes on with Sarvam's answer. In the last run 0 of 72 were late. It also added one app that was not needed in 5 of 72 requests, which costs a few tokens.

What it may do is fixed in code (`combine` in `decide.py`): join jobs, add an app it is at least 80% sure of, and turn on `may_send`. Turning that on only gives the worker the tool: **the user's yes is still needed**. It never gives the yes.

## What we give up
- **ROX must pick the right apps.** If she misses one, the worker cannot do that part. It has to say so, and the job must start again with that app.
- **Linked steps are sometimes split** by Sarvam alone. The check fixed every case in our set. 
- **One more company sees the sentence.** The check sends what the user said to OpenAI.
- **A yes needs saved state.** A waiting job survives a new worker here, with the saved state in memory. Postgres and Temporal are not tested yet.
- **Shortened tool text drops examples and details,** which can hurt with rarely used fields.
- **Sarvam is faster, Luna follows long tasks more closely.** Sarvam also has the small window and 60 requests a minute, shared with the live call.

## Files and commands
| File | What it is |
|---|---|
| `front.py`, `desk.py`, `worker.py` | ROX's three tools, the board, the ReAct worker with its gateway |
| `apps.py`, `tools.json` | The test doubles, and the real tool inputs, shortened |
| `test_desk.py` | Free tests: every write waits, no double send, changes, failures, limits, restart |
| `decide.py` | The check with the Decisions API |
| `measure_*.py` | The paid measurements |
| `fetch_tools.py` | Reads the tool inputs again through the Composio CLI |

From `agent/`:
```
uv run pytest tests/subagents -q
uv run --env-file ../.env python tests/subagents/measure_front.py
uv run --env-file ../.env python tests/subagents/measure_decide.py
uv run --env-file ../.env python tests/subagents/measure_tools.py sarvam
uv run --env-file ../.env python tests/subagents/measure_talk.py sarvam
uv run --env-file ../.env python tests/subagents/measure_workers.py sarvam 1 5
uv run --env-file ../.env python tests/subagents/measure_safety.py sarvam
```
