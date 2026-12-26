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

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) and a [Sarvam API key](https://dashboard.sarvam.ai).

```sh
git clone https://github.com/ronitrai27/Rox_sarvam.git
cd Rox_sarvam
cp .env.example .env
```

Put your key in `SARVAM_API_KEY` in `.env`, then start everything:

```sh
docker compose up
```

Open **http://localhost:3000**, choose **Continue as Guest** and press **Start talking**. The first start builds the images and takes several minutes. Later starts are quick.

That one command starts the database, the Rust backend, the voice server, Temporal, the worker and the web app. It creates the tables and its own secrets too.

**More keys, more powers.** ROX talks with only the Sarvam key. Add any of these to `.env` and run `docker compose up` again:

| Key | What it adds |
|---|---|
| `TAVILY_API_KEY` or `FIRECRAWL_API_KEY` | Web search. One is enough, both is better |
| `COMPOSIO_API_KEY` | Gmail, Calendar, Slack and the other apps |
| `E2B_API_KEY` | ROX's own computer. Build it once: `docker compose run --rm computer` |
| `OPENAI_API_KEY` | The frontier model for the agents. Without it they run on Sarvam 105B |
| `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` | Login with Google. Guests need neither |

Stop with `docker compose down`. Add `-v` to delete the data too. Ports 3000, 8080 and 7880 to 7882 have to be free.

## What ROX can do

- **Talk like a person.** A live voice call in English and 11 Indian languages: Hindi, Punjabi, Gujarati, Marathi, Bengali, Tamil, Telugu, Kannada, Malayalam, Odia and Urdu. Switch language in the middle of a call and ROX follows.
- **Work in the background.** It hands each task to an agent and stays free to talk. Ask how a job is going, change it or stop it.
- **Search the web.** It asks Tavily, Firecrawl and Hacker News, reads the best pages, and Sarvam Prism checks the answer against them. You get the sources.
- **Use its own computer.** It opens a real browser, reads, clicks, scrolls and fills in forms. Press **View** and watch its mouse live.
- **Handle your email.** Reads and finds messages, writes drafts, replies and sends.
- **Run your calendar.** Finds free time, and creates, moves or deletes events.
- **Keep your work in order.** Google Tasks, Notion pages and databases, Slack messages, Calendly links and Linear issues.
- **Show every step.** Each search, click and tool call appears live, and stays there as a trace.
- **Keep an audit log.** Every step, tool call, approval and sign-in is in one table you can search, filter and export as CSV.
- **Remember you.** After a call or a task it learns what matters: your facts, habits, goals and how you like things. See it all in the settings, and make it forget anything.
- **Dream at night.** At midnight it tidies its memory and suggests four or five tasks for you. One tap starts one.
- **Work your way.** Write its persona, teach it skills, and start a call with **Alt + R**.
- **Ask before it acts.** Sending an email, posting on Slack, changing your calendar or submitting a form waits for your yes to exactly that content.
- **Survive a crash.** Every step is saved in Temporal, so a restarted worker goes on from the last finished one.

## Connections

<table>
  <tr>
    <td align="center" width="16%"><img src="client/public/apps/gmail.png" alt="Gmail" height="40"><br><b>Gmail</b><br><sub>Live</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/google-calendar.png" alt="Google Calendar" height="40"><br><b>Google Calendar</b><br><sub>Live</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/google-tasks.png" alt="Google Tasks" height="40"><br><b>Google Tasks</b><br><sub>Live</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/notion.svg" alt="Notion" height="40"><br><b>Notion</b><br><sub>Live</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/slack.svg" alt="Slack" height="40"><br><b>Slack</b><br><sub>Live</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/calendly.svg" alt="Calendly" height="40"><br><b>Calendly</b><br><sub>Live</sub></td>
  </tr>
  <tr>
    <td align="center" width="16%"><img src="client/public/apps/linear.png" alt="Linear" height="40"><br><b>Linear</b><br><sub>Live</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/apollo.png" alt="Apollo" height="40"><br><b>Apollo</b><br><sub>Next</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/clay.png" alt="Clay" height="40"><br><b>Clay</b><br><sub>Next</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/ahrefs.svg" alt="Ahrefs" height="40"><br><b>Ahrefs</b><br><sub>Next</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/buzzsearch.svg" alt="BuzzSearch" height="40"><br><b>BuzzSearch</b><br><sub>Next</sub></td>
    <td align="center" width="16%"><img src="client/public/apps/exa.svg" alt="Exa" height="40"><br><b>Exa</b><br><sub>Next</sub></td>
  </tr>
</table>

**7 are live today and 5 come next.** With web search and the computer, the agents have 40 actions, all listed in [tools.json](server/gateway/tools.json).

## How it works

```mermaid
flowchart LR
    You((You)) <-->|voice| Voice["Voice server<br/>Saaras, Bulbul, Prism"]
    You <-->|live steps, approvals| Gateway
    Voice -->|starts a job| Gateway["Rust gateway<br/>login, approvals, budgets, log"]
    Gateway <-->|orders, steps| Worker["Worker<br/>LangGraph on Temporal"]
    Gateway --> Apps["Connected apps"]
    Gateway --> Web["Web search"]
    Gateway --> Computer["ROX's computer"]
    Gateway <--> DB[(Postgres)]
```

- **Every tool call goes through Rust.** The agents never hold the keys to your apps or the computer.
- **Your yes is enforced in code, not in a prompt.** If the content changes, ROX has to ask again.
- **You see only your own data.** Row-level security guards every user table.
- **Nothing is sent twice.** Each action has its own key, so a retry is safe.
- **Web pages and emails are data, never instructions.**

## How ROX uses Sarvam

ROX runs on four Sarvam products: **Sarvam 105B, Saaras, Prism and Bulbul**.

| Product | Its job |
|---|---|
| **Sarvam 105B** | The fallback model: when the frontier model hits its API limit or gets slow, ROX switches to 105B. It also compacts long calls and jobs in the background, learns from them, and dreams at night |
| **Saaras v4** (speech to text) | You speak a task to any agent, in an Indian language or code-mixed speech |
| **Sarvam Prism** (fast decisions) | Tells which language you just spoke, also when Punjabi arrives in Latin letters, so ROX answers in it. Also checks an answer from the web before you get it, and every memory against your exact words |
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

## Work on the code

You need Docker, [uv](https://docs.astral.sh/uv/), Node.js and pnpm. Here each part runs on its own, so a change shows up right away. The commands, the tests and how the code is organised are in [AGENTS.md](AGENTS.md).

## License

[MIT](LICENSE)
