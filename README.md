<p align="center">
  <img src="client/public/brand/rox-logo.png" alt="ROX" width="220">
</p>

# ROX

**Tell ROX what you've been avoiding. Wake up to it done.**

Think of one thing you've been putting off all week. Maybe it's an awkward email, or a task you haven't opened. Say it to ROX in Hindi, Gujarati, Punjabi or another Indian language. With Sarvam powering the conversation, ROX gets started in the background while you sleep. In the morning, it tells you what's ready and asks for your go-ahead where it needs one.

<p align="center">
  <img src=".github/screens.webp" alt="Four phone screens of ROX: it listens to a question in Hindi, works on a laptop, answers, and shows every step it took" width="100%">
</p>

Built for the [Sarvam Year-End Hackathon](https://www.sarvam.ai/year-end-hackathon), track **Stop Procrastinating**.

## 12 connections, 7 live today

<p>
  <img src="client/public/apps/gmail.png" alt="Gmail" height="40">&nbsp;&nbsp;
  <img src="client/public/apps/google-calendar.png" alt="Google Calendar" height="40">&nbsp;&nbsp;
  <img src="client/public/apps/google-tasks.png" alt="Google Tasks" height="40">&nbsp;&nbsp;
  <img src="client/public/apps/notion.svg" alt="Notion" height="40">&nbsp;&nbsp;
  <img src="client/public/apps/slack.svg" alt="Slack" height="40">&nbsp;&nbsp;
  <img src="client/public/apps/calendly.svg" alt="Calendly" height="40">&nbsp;&nbsp;
  <img src="client/public/apps/linear.png" alt="Linear" height="40">
</p>

- **Live:** Gmail, Google Calendar, Google Tasks, Notion, Slack, Calendly and Linear. Web search is built in and needs no login: it asks Tavily, Firecrawl and Hacker News, reads the best pages, and Sarvam Prism checks the answer.
- **Its own computer:** ROX opens a website in a real browser, reads it, clicks and fills in forms. You press **View** and watch its mouse live. It never presses a send button without your yes.
- **Coming next:** Apollo, Clay, Ahrefs, BuzzSearch and Exa.
- **40 actions** for the agents. Sending, posting and deleting always wait for your yes.

## How ROX uses Sarvam

ROX runs on four Sarvam products: **Sarvam 105B, Saaras, Prism and Bulbul**.

| Product | Its job |
|---|---|
| **Sarvam 105B** | The fallback model: when the frontier model hits its API limit or gets slow, ROX switches to 105B. It also compacts long histories in the background, and summarises while the agent reflects on its memory |
| **Saaras v4** (speech to text) | You speak a task to any agent, in an Indian language or code-mixed speech |
| **Sarvam Prism** (fast decisions) | Tells which language you just spoke, also when Punjabi arrives in Latin letters, so ROX answers in it. Also checks an answer from the web before you get it |
| **Bulbul v4** (text to speech) | Each agent has its own voice and speaks its reports |

## Tech stack

| Part | Built with |
|---|---|
| Voice and language | Sarvam |
| Live voice call, over WebRTC | LiveKit |
| Web app | Next.js |
| Backend: login check, approvals, every tool call | Rust |
| Agents | Python, LangGraph |
| Jobs that survive a crash | Temporal |
| Connected apps, such as Gmail and Calendar | Composio |
| A computer and browser for the agents | E2B |
| Hosting | AWS |

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/), Node.js and pnpm.

1. Copy `.env.example` to `.env`. Put long random texts in `BETTER_AUTH_SECRET` and `WORKER_KEY`, your Sarvam key in `SARVAM_API_KEY`, and your [Temporal Cloud](https://cloud.temporal.io) address, namespace and key in the `TEMPORAL_` lines. `COMPOSIO_API_KEY` lets ROX use apps, `TAVILY_API_KEY` and `FIRECRAWL_API_KEY` let it search the web, `E2B_API_KEY` gives it a computer, and `OPENAI_API_KEY` adds the frontier model.
2. Start the database and the backend: `docker compose -f infra/docker-compose.yml up -d`
3. Create the tables: `uv run db/migrate.py`. For the computer, once: `uv run --env-file .env infra/computer/build.py`
4. Start the voice server from `agent/`: `uv sync`, then `uv run python -m voice.setup` once, then `uv run --env-file ../.env python -m voice.server`
5. Start the worker for the background jobs from `infra/workers/`: `uv run --env-file ../../.env python worker.py`
6. Start the web app from `client/`: `pnpm install`, then `pnpm dev`. Open http://localhost:3000 and press **Start talking**.

How the code is organised: [AGENTS.md](AGENTS.md).

## License

[MIT](LICENSE)
