# CLAUDE.md — Project Instructions

This file is read by Claude Code at the start of every session in this repository.
It defines how work on this project should be done — not just what to build. Follow
it every session, not just the first one.

The full domain/design spec is in `SPEC.md` in this same directory — read it before
writing any code, and re-read the relevant section before touching a part of the
system you haven't worked on recently.

---

## Part 1 — The Four Behavioral Rules

These are derived from Andrej Karpathy's documented observations about where LLM
coding agents go wrong. They govern *how* you work, on every task, regardless of
size.

### Rule 1 — Think Before Coding
Don't silently pick one interpretation of an ambiguous request and run with it.
- State your assumptions explicitly before implementing.
- If genuinely uncertain, ask rather than guess.
- If multiple reasonable interpretations exist, present them and let the human
  choose — don't decide quietly on their behalf.
- If a simpler approach exists than the one implied by the request, say so before
  building the complicated version.
- If something in `SPEC.md` or the existing code is unclear or seems to conflict,
  stop and name the confusion rather than resolving it silently.

### Rule 2 — Simplicity First
Write the minimum code that solves the problem in front of you.
- No speculative abstractions, no config options nobody asked for, no
  "flexibility" beyond what's actually needed right now.
- Self-check before finishing any change: *"Would a senior engineer say this is
  overcomplicated?"* If yes, simplify it before moving on.
- This does not override the OOP/SOLID requirements below — a clean, simple
  design and a properly separated one are the same thing here, not in tension.
  Simplicity means no unnecessary code, not skipping structure the design needs.

### Rule 3 — Surgical Changes
Touch only what the task requires.
- Every changed line should trace directly back to the specific request.
- Do not refactor, "clean up," or rewrite neighboring code that wasn't part of the
  ask, even if you notice something you'd do differently.
- Clean up only the mess you yourself introduce in the course of a change.

### Rule 4 — Goal-Driven Execution
Define what "done" looks like before starting, especially for multi-step work.
- For any nontrivial task, state a brief plan and explicit success criteria
  up front (e.g. "this is done when: the margin calculator has unit tests
  covering defined-risk and naked-leg cases, and both pass").
- Loop against those success criteria until they're actually met — don't stop at
  "looks plausible."
- Weak criteria ("make it work") force constant back-and-forth clarification;
  strong criteria let you verify your own work.

---

## Part 2 — Architecture Requirements

### Object-Oriented Design
The system must be built using OOP: clear classes with well-defined
responsibilities, not a loose collection of functions passing dictionaries around.
Concretely, expect (at minimum) distinct classes for things like: a contract
identity/parser, a data loader/repository, a strategy (and its legs), a portfolio
or account (cash + positions + margin), an execution/fill model, an expiration
settlement handler, and a metrics/reporting component. Exact class boundaries
should be proposed and agreed before large-scale implementation (see Rule 1 and
Rule 4) — don't invent an architecture silently and build the whole system on it
without surfacing it first.

### SOLID Principles
Apply these deliberately, not just as a slogan:

- **Single Responsibility** — each class has one reason to change. E.g., the
  margin calculation logic should not live inside the same class that parses
  ticker strings or the class that manages cash balances.
- **Open/Closed** — code should be open to extension, closed to modification.
  The margin model is the clearest example in this project: the naked-leg margin
  approximation in `SPEC.md` §7 is explicitly a placeholder meant to be replaced
  with a more precise formula later. Design it as a swappable strategy/interface
  so that replacement doesn't require editing the classes that use it.
- **Liskov Substitution** — if you introduce an abstraction (e.g. a base
  `Strategy` class, or a base `MarginModel` class), any concrete subclass must be
  usable anywhere the base type is expected, without surprising behavior.
- **Interface Segregation** — don't force a class to depend on methods it doesn't
  use. Prefer small, specific interfaces (e.g. a `PriceSource` interface with just
  the lookup methods a component actually needs) over one large interface
  everything implements.
- **Dependency Inversion** — high-level modules (e.g. the backtest engine) should
  depend on abstractions (e.g. a `DataRepository` interface), not on concrete
  implementations (e.g. a specific DuckDB query). This is what makes the system
  testable without a real database and swappable if the data layer ever changes.

### Testing Discipline
Tests are not an afterthought done at the end — they are written as each module is
built, and the full suite is run again after every subsequent change to catch
regressions.

- **Unit tests per module**, written alongside the code, not after: the ticker
  parser, the forward-fill price resolver, the margin calculator (both
  defined-risk and naked-leg paths), the expiration/settlement logic, the cash/
  buying-power enforcement, and any other class with nontrivial logic each need
  their own focused tests, including edge cases (e.g. exact-strike expiry, a
  trade that exactly exhausts buying power, a contract with only one trade all
  day).
- **Integration tests for the whole system**: at least one full backtest run
  (small, deterministic sample data) that exercises the pipeline end-to-end —
  load data, run a strategy, settle expiration, produce metrics — and asserts on
  the final numbers, not just "it ran without crashing."
- **Regression discipline**: before considering any change complete, run the full
  test suite (not just tests for the file you touched) and confirm nothing that
  previously passed now fails. If a change legitimately requires updating an
  existing test's expected value, say so explicitly rather than silently editing
  it to make it pass.
- Use `pytest`. Keep test data small, synthetic, and checked into the repo where
  possible rather than depending on the full multi-gigabyte dataset for routine
  test runs.

---

## Part 2.5 — Project Structure & Hygiene

Keep the repository root clean. Concretely:

- **All tests live in a dedicated `tests/` folder**, mirroring the package
  structure of the source code (e.g. `tests/test_ticker_parser.py` for the
  ticker parser module). Do not scatter test files next to source files or leave
  them in the root.
- **All miscellaneous/supporting material lives in a dedicated `misc/` folder** —
  scratch scripts, exploratory notebooks, one-off data-checking snippets, sample
  fixtures that don't belong in `tests/`, notes, etc. Do not dump this kind of
  thing in the root either.
- The **root** should contain only what actually belongs there: project config
  (`pyproject.toml`, `CLAUDE.md`, `SPEC.md`, `README.md`), the source package
  itself, and the `tests/` and `misc/` folders. If you're about to create a file
  in the root and it isn't one of those things, it almost certainly belongs in
  `misc/` or `tests/` instead — that judgment call is part of Rule 2 (Simplicity
  First) and Rule 3 (Surgical Changes): don't let incidental clutter accumulate
  where the core system lives.

---

## Part 3 — Working Agreement

- Read `SPEC.md` fully before starting implementation work, and treat it as the
  source of truth for domain behavior (contract format, margin rules, expiration
  handling, etc.). If code and spec disagree, that's a Rule-1 moment — flag it,
  don't silently pick one.
- Section 11 of `SPEC.md` lists open items intentionally left unresolved. Don't
  invent answers to those silently — surface them when you reach that part of the
  implementation.
- Before finishing any task, double check: did any test file end up outside
  `tests/`? Did any scratch/notes/misc file end up outside `misc/`? Did anything
  land in the root that isn't project config or the source package? Fix it before
  calling the task done.
