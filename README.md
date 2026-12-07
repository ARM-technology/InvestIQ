# InvestIQ — AI-Assisted Investment Task & X Posting CLI

InvestIQ is a lightweight Python command-line interface (CLI) for managing scheduled investment research tasks, generating concise market updates with Google Gemini, and publishing posts to X via GraphQL while storing task and message records locally in SQLite.

---

## Features

- **Direct Gemini AI Chat:** Interactive terminal chat powered by your configured Gemini model (`gemini-2.5-flash` by default).
- **Local Task Scheduler (SQLite):** Create, update, list, and delete **one-time** (`once`) or **recurring** (`interval`) tasks in `investiq.db`.
- **Background Autonomous Agents:** Run non-blocking background worker threads (`threading.Thread`) that monitor SQLite for live schedule changes or task deletions, generate concise investment posts (`<= 115` chars prompt / `<= 120` chars strict validation), and publish automatically.
- **RAM-Only X Session Security:** X session credentials (`user_id`, `auth_token`, `ct0`, and optional `x-client-transaction-id`) are held strictly in memory (`RAM_X_SESSION`) and are never written to disk or SQLite.
- **Offline Fallback & Logging:** If X credentials are not loaded in RAM, background agents still generate and archive posts locally in the SQLite `messages` table.

---

## Project Structure

```text
InvestIQ/
├── main.py          # Entry point launching the CLI
├── cli.py           # Interactive CLI menus, Gemini API client, and background agent workers
├── savedata.py      # SQLite database initialization and CRUD operations (tasks & messages)
├── saveapienv.py    # .env configuration manager for GEMINI_API_KEY and GEMINI_MODEL
├── sends.py         # X GraphQL (CreateTweet) request builder and 120-char validator
├── investiq.db      # Auto-generated SQLite database
└── .env             # Local Gemini API configuration (not tracked in Git)