# BudgetWise

**An AI savings coach for people with irregular income.** You set one savings goal, BudgetWise
gives you an exact amount to put away each week, and an AI coach explains your real spending in
plain words.

CEN 4930 AI Agent Studio, Team Project 3, FGCU, Fall 2026.

> **Earlier versions (M1 to M4)** are in our first repository:
> [erFig/TeamProject3_M4](https://github.com/erFig/TeamProject3_M4). This repository is the
> final version, rebuilt after user testing. See [What changed from M4](#what-changed-from-m4).

---

## Contents

1. [What BudgetWise does](#what-budgetwise-does)
2. [How to run it](#how-to-run-it)
3. [The four tabs](#the-four-tabs)
4. [How it works](#how-it-works)
5. [What changed from M4](#what-changed-from-m4)
6. [Tests](#tests)
7. [Tools for testing sessions](#tools-for-testing-sessions)
8. [Project files](#project-files)

---

## What BudgetWise does

Students, gig workers and anyone whose pay changes week to week find it hard to save, because
"save $50 a week" doesn't fit a week when work was slow. BudgetWise helps them build **one
savings fund**, one week at a time.

- **One goal, one weekly amount.** Tell it what you are saving for, how much, and by when. It
  works out exactly how much to put in each week, and tells you if you are on track.
- **Your real spending.** Type what you spent ("12 lunch"), or drop in CSV files from your bank
  and credit card. It shows where your money goes and what is left over each month.
- **An AI coach that is always checked.** The coach explains your numbers and gives specific
  advice ("Groceries were $638, mostly Publix. A quarter less frees $159.50 a month"). Every
  dollar amount it writes is checked against your data before you see it.

---

## How to run it

You need **Python 3.10 or newer**. Node is not needed: the web app is already built.

### 1. Get the code and install

Windows (PowerShell):

```powershell
git clone https://github.com/erFig/BudgetWise-TeamProject3.git
cd BudgetWise-TeamProject3
python -m venv venv
.\venv\Scripts\pip install -r requirements.txt
```

Mac or Linux:

```bash
git clone https://github.com/erFig/BudgetWise-TeamProject3.git
cd BudgetWise-TeamProject3
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

### 2. Add the AI key (optional)

Copy `.env.example` to a new file called `.env`, then put the NRP key from the course after
`NRP_API_KEY=`. The NRP address is already filled in.

```powershell
copy .env.example .env
```

`.env` is never committed. **Without a key the app still works**: you see the same numbers, and
the coach's messages are written by code instead of the AI.

### 3. Start it

```powershell
.\venv\Scripts\python run.py        # Mac or Linux: ./venv/bin/python run.py
```

Your browser opens at **http://127.0.0.1:8020**. Press **Ctrl+C** to stop.

When it starts, it prints what it found:

```
BudgetWise v2 is running at http://127.0.0.1:8020  (press Ctrl+C to stop)
AI coach: on (gpt-oss)
```

### 4. Try it

- **Quickest:** on the first screen, click **Explore with a sample person**. This loads Maya, a
  student who delivers food and tutors, so her pay arrives at random times.
- **Your own way:** set up a goal, then open the **Spending** tab and drop in the CSV files from
  `samples/` or `tests/fixtures/`. You can drop several at once.

---

## The four tabs

| Tab          | The question it answers   | What is on it                                                                                                                                                |
| ------------ | ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Home**     | "Am I on track?"          | Your goal and progress, this week's amount, today's tip from the coach, and a box to type what you spent or earned.                                          |
| **Spending** | "Where does my money go?" | Pick a month: the AI review of that month, a category chart, a day-by-day chart, money in and out, statement upload, and every entry with search and delete. |
| **Coach**    | "What should I do?"       | Ask anything about your money. Answers use your real numbers and name your real stores.                                                                      |
| **You**      | "Change my goal."         | Edit the goal amount or date, see past goals, and manage your data.                                                                                          |

Under key numbers there is a small grey line showing the math, for example
_"$490.00 to go ÷ 12 weeks left, rounded up to the cent"_, so anyone can check it.

---

## How it works

![BudgetWise architecture](docs/architecture.png)

The design follows one rule: **code does the math, the AI explains it, and you confirm anything
that gets saved.**

| Job                                                               | Who does it                             | Why                                                                |
| ----------------------------------------------------------------- | --------------------------------------- | ------------------------------------------------------------------ |
| Every number on screen (weekly plan, on track, totals, left over) | Code (`bw/engine.py`)                   | Numbers have to be right every time.                               |
| Reading what you type ("$12 lunch and $4 coffee")                 | Code (`bw/parse.py`)                    | In testing, normal sentences confused the AI.                      |
| Reading bank and card statements                                  | Code (`bw/importer.py`, `bw/ledger.py`) | Bank or card is worked out per file, and nothing is counted twice. |
| Saving anything                                                   | A form you confirm                      | You always see what gets saved. The AI cannot save.                |
| The daily tip, chat answers, the monthly review                   | AI agents (`bw/ai.py`)                  | This is where AI actually helps: explaining and advising.          |

### The three AI agents

All three use the OpenAI Agents SDK with the `gpt-oss` model on NRP. They can only read. None
of them has tools, and none of them can change your data.

| Agent        | What it writes                 | What it reads                                                                                                                                               |
| ------------ | ------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Coach**    | The daily tip on Home          | Your goal's name and one fact the code picked for today                                                                                                     |
| **Advisor**  | Answers in the Coach tab       | A fact sheet the code builds, the most useful findings, a guide to how the app works, and the best-matching budgeting guide (CFPB and Penn State Extension) |
| **Reviewer** | The monthly review on Spending | What the code found in that month, most useful first                                                                                                        |

### Safety checks around every AI answer

1. **Before the AI:** a guardrail blocks private data (card numbers, passwords), off-topic
   requests (investing, taxes) and attempts to trick the AI. Keyboard mashing never reaches it.
2. **After the AI:** every dollar amount must appear in your data. If one doesn't, the AI gets
   one retry. If it fails again, you see an answer worked out by code instead.
3. **Always:** a time limit, a fixed answer shape that code checks, and buttons chosen by code
   rather than the AI.

---

## What changed from M4

M4 had many features and a large multi-agent system. User testing showed that people found it
hard to follow, and that its numbers and conversations were not reliable enough. We rebuilt it
around one promise: **help someone build one savings fund.**

|                               | M4                                                                                        | Final version                                                              |
| ----------------------------- | ----------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| **Main idea**                 | Budget tracker, safe-to-spend calculator, bill forecaster and advisor in one chat         | One savings goal, with an exact weekly amount                              |
| **Who decides the next step** | The AI routed every message, chose tools and asked follow-up questions                    | Code reads the message, you confirm a form, then code saves it             |
| **Saving data**               | The AI saved records through tools, and sometimes said something was saved when it wasn't | Only checked forms can save. The AI can only read.                         |
| **Numbers**                   | "Safe to spend" needed your balance, payday and bills, which users often didn't know      | Only numbers that can be exact: weekly plan, on track, spending, left over |
| **Agents**                    | Several agents with handoffs, an MCP tool server and a vector database                    | Three read-only agents, each with one narrow job. No handoffs.             |
| **Conversation**              | The AI and a separate question controller could both ask at once, causing loops           | One flow. The coach never ends with a question.                            |
| **Screens**                   | Agent timelines, tool activity and setup questions on one page                            | Four tabs, each answering one question                                     |
| **Statements**                | One bank CSV format                                                                       | Almost any CSV, bank or card worked out per file, safe to upload twice     |
| **Testing**                   | Unit tests of single functions                                                            | Unit tests, browser tests, and saved test sessions that keep every run     |

**What we learned:** AI is useful for explaining and personal advice. Code should own the math,
the flow and the saving. A focused product is more useful than a complicated one.

### Changes after our user testing

| What testers told us                              | What we changed                                                |
| ------------------------------------------------- | -------------------------------------------------------------- |
| The app looked unfinished                         | A cleaner design with four simple tabs                         |
| Hard to tell if they were on track                | "On track" or "Behind", with the reason and the math shown     |
| The AI made up numbers                            | Every amount is checked. Answers name real stores and amounts. |
| They wanted their real bank data, not typing      | Statement upload that reads almost any CSV                     |
| Some numbers were guesses ("you'll reach it on…") | All forecasts removed. Only exact numbers remain.              |

---

## Tests

```powershell
.\venv\Scripts\python -m pytest -q tests
```

You should see **152 passed**. The tests cover:

- **The money math** (`test_engine.py`): weekly plan, on track, monthly totals, rounding. Every
  expected answer was worked out by hand.
- **Statements** (`test_import.py`): the four statements from our 30 Nov test run in
  `tests/fixtures/` with hand-checked totals, messy and homemade files, wrong files, and 400
  randomly damaged files that must never crash the app.
- **Reading what you type** (`test_parse.py`): the exact sentences that failed in testing.
- **The AI safety checks** (`test_ai.py`): uses a fake AI, so no network is needed.
- **The API, the developer log and saved test sessions** (`test_api.py`, `test_devlog.py`,
  `test_archive.py`).

**Final evaluation.** 13 cases built from the failures our M4 testers hit, plus the two M3 safety
cases. Four of them call the real AI, so it needs the NRP key in `.env`:

```powershell
.\venv\Scripts\python tests/run_final_eval.py
```

Result on 30 Nov 2026: **13 of 13 passed**. The results are in `tests/results/final_eval_results.json`.

---

## Tools for testing sessions

These are for the team. They are off unless you turn them on in `.env`.

| Setting in `.env`       | What it does                                                                                                                                                          |
| ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `BUDGETWISE_DEVLOG=1`   | Writes every AI turn and everything you do to `logs/dev_turns.jsonl`: what you typed, the exact prompt sent to the AI, its reply, and whether the checks accepted it. |
| `BUDGETWISE_DEVTOOLS=1` | Adds a **Testing tools** card at the bottom of the You tab to save a run and start fresh.                                                                             |

**To save a run and start fresh**, stop the app and run:

```powershell
.\venv\Scripts\python reset.py --note "panel test 1"
```

Each run is saved in `testing/` with its database, its log and a summary.
`testing/README.md` lists every run side by side, so you can see if the AI is improving.
Both `logs/` and `testing/` hold your own data, so they are never committed.

---

## Project files

```
run.py              starts the app
reset.py            saves a test run and starts fresh
requirements.txt    Python packages
.env.example        settings to copy into .env

bw/                 the Python backend
  engine.py         every number: weekly plan, on track, totals, left over
  parse.py          reads typed sentences like "$12 lunch"
  importer.py       reads any CSV statement
  ledger.py         every save to the database, including statement imports
  ai.py             the three AI agents and their safety checks
  guardrails.py     the checks before and after the AI
  knowledge.py      finds the best budgeting guide for a question
  api.py            the web API the screens use
  db.py             the SQLite database (one file in data/)

web/                the React app (web/dist is already built)
knowledge/          five short budgeting guides (CFPB, Penn State Extension)
samples/            a bank CSV and a credit card CSV to try
tests/              the tests, and tests/fixtures with four real-format statements
docs/               the architecture diagram
```
