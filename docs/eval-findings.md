# Apple's on-device model sends an off-format date on 89% of tool calls that include one

While building [private-agent](https://github.com/rajanshxrma/private-agent) — a macOS menu bar assistant that runs entirely on Apple's on-device Foundation Models — I ran a 63-trial eval across three of its four tools (file search, calendar, reminders; email drafting wasn't tested) instead of the handful of manual spot-checks most side projects settle for. It caught a bug invisible at small sample sizes: **on 89% of the calls that included a date (48 of 54), the on-device model sent one that wasn't in the `MM/DD/YYYY` format the tools ask for.**

## Not a formatting problem

The first version of this agent asked the model to return a due date as `MM/DD/YYYY`. Early manual testing showed occasional drift — the model would send back `"today"` as a literal string instead of an actual date. That looked like a prompt-engineering problem: tighten the instruction, add an example, move on.

It wasn't. Running the same request through varied phrasing — `"remind me to X"`, `"...today"`, `"...tomorrow"`, `"...next week"`, `"...in 3 days"`, `"...this weekend"` — 63 times against the real model (no mocks, every created reminder/event verified to exist then cleaned up) surfaced something different: the model wasn't just sending plain words like `"today"`. It was often **computing its own specific YYYY-MM-DD dates**, and dates in 2024-2025 were common outputs in a July 2026 run. The eval counted the format only, it didn't score whether each date was right. It appears to reason about relative dates (`"tomorrow"`, `"next week"`) from an internal notion of "today" that doesn't match the real current date, and occasionally invented a due date even when the request had none.

A 3-5 call spot check would have reported anywhere from "looks fine" to "totally broken" depending on which calls you happened to run — small samples here are close to a coin flip. The 89% number only exists because the eval ran the same class of request enough times to stop being noise.

## The fix: don't trust the model's arithmetic

The policy that came out of this ([`_dates.py`](https://github.com/rajanshxrma/private-agent/blob/main/src/private_agent/tools/_dates.py)) is simple and, in hindsight, obvious for anything an LLM is asked to compute rather than merely transcribe:

- Recognize a small set of relative phrases (`today`, `tomorrow`, `next week`, `this weekend`, `in N days`) and compute the actual date **in code**, from the real system clock — never ask the model to do the arithmetic.
- If the model sends anything else that isn't already `MM/DD/YYYY`, including a plausible-looking `YYYY-MM-DD`, **drop it** rather than act on it. A reminder with no due date is a much smaller problem than one with a confidently wrong one silently created on someone's calendar.

The lesson holds well past this one project: an LLM's tool-calling output can be syntactically perfect — right format, right field, right type — and still be substantively wrong in a way that only shows up under a real evaluation loop, not a one-off smoke test. Anything the model is computing rather than copying (dates, arithmetic, unit conversions) is worth an independent verification path before it's allowed to take an action with side effects.

## Methodology, for anyone running a similar eval

- 63 real trials, no mocked model calls, across 6 task phrasings x up to 8 due-date phrasings for reminders, plus dedicated calendar and file-search templates.
- Every artifact the agent actually created (reminders, calendar events) was verified to exist via AppleScript, then deleted — the eval leaves no trace and doesn't take the model's word for what it did.
- Full script: [`scripts/eval_agent.py`](https://github.com/rajanshxrma/private-agent/blob/main/scripts/eval_agent.py).

## Addendum: a form of it the safety net can't catch

Adding a second, faster tool-calling backend (a local MLX model, alongside the on-device one) showed where that safety net stops: the on-device model's dates were usually off in *format*, which is precisely what `_dates.py`'s trust check was built to reject. Running the same 63-trial task set through MLX's tool-calling (`scripts/eval_mlx_tools.py`) found tool-selection just as reliable as the on-device model (100%, 0% hallucinated tool names). On dates, 37 of the 46 it sent weren't in `MM/DD/YYYY`, which the existing check handles. The other 9 came back as an already-valid `MM/DD/YYYY` string, and the eval didn't score whether those were right.

Because those dates are already in the trusted format, `_dates.py`'s existing policy (trust anything that looks like `MM/DD/YYYY`, reject anything else) has no way to check them. A wrong one would sail through as a legitimate user-provided date and land a real, wrong-dated reminder or event on the calendar, silently.

One mitigation was tried: adding an explicit instruction to MLX's system prompt telling it to pass relative phrases (`tomorrow`, `next week`, ...) through unchanged rather than computing an absolute date itself. Re-running the eval showed it helped shift more calls into the safe, code-computed path (format "drift", now actually the desired outcome, rose from 53% to 80%), but did nothing for the remaining calls. The model still self-computes a date some of the time, and nothing checks it when it does.

Given that, `run_mlx_tools` exists as a real, tested capability (see `src/private_agent/router.py`) but isn't the default for `create_reminder`/`create_calendar_event` — only for tools with no date argument, like `search_files`, where it measured cleanly. The broader lesson from the first finding held exactly where it mattered most: a second model, a second architecture, and the same category of risk, this time one layer deeper.

Source for the whole project, including this fix, is at [github.com/rajanshxrma/private-agent](https://github.com/rajanshxrma/private-agent).
