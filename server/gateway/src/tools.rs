//! Every tool call of every agent: is it allowed, does it need a yes, did it run already? Then it runs once and is written down.
//! The web tools go away when their calls or half of the job's tokens are used, and the computer when three quarters of the tokens or
//! almost all rounds are used, so there is always enough left to write the answer.

use std::sync::LazyLock;
use std::time::Instant;

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sqlx::Row;
use uuid::Uuid;

use crate::{composio::{self, Failure}, computer, error::Error, events, jobs, routes::App, user::User, work::MAX_THOUGHTS};

const LONGEST_SHOWN: usize = 3000;
const WEB: &str = "web";
const MOST_WEB_CALLS: i64 = 6;
const ROUNDS_FOR_THE_REPORT: i64 = 3;

#[derive(Clone, Serialize, Deserialize)]
pub struct Tool {
    pub name: String,
    pub app: String,
    pub doing: String,
    pub needs_yes: bool,
    description: String,
    schema: Value,
}

#[derive(Clone, Deserialize)]
pub struct Call {
    call: String,
    tool: String,
    args: Value,
}

#[derive(Serialize)]
pub struct Outcome {
    state: &'static str,
    result: String,
}

static TOOLS: LazyLock<Vec<Tool>> = LazyLock::new(|| serde_json::from_str(include_str!("../tools.json")).expect("tools.json"));

pub fn is_app(name: &str) -> bool {
    TOOLS.iter().any(|tool| tool.app == name)
}

pub fn allowed(apps: &[String], may_send: bool) -> Vec<Tool> {
    TOOLS.iter().filter(|tool| apps.contains(&tool.app) && (may_send || !tool.needs_yes || tool.app == computer::APP)).cloned().collect()
}

pub async fn offered(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, job: Uuid) -> Result<Vec<Tool>, sqlx::Error> {
    let row = sqlx::query(
        "SELECT apps, may_send, tokens < token_limit / 2 AS rich, tokens < token_limit / 4 * 3
         AND (SELECT count(*) FROM events WHERE job_id = $1 AND kind = 'thought') < $2 AS may_go_on FROM jobs WHERE id = $1",
    )
    .bind(job)
    .bind(MAX_THOUGHTS - ROUNDS_FOR_THE_REPORT)
    .fetch_one(&mut **tx)
    .await?;
    let mut tools = allowed(&row.try_get::<Vec<String>, _>("apps")?, row.try_get("may_send")?);
    if !row.try_get::<bool, _>("rich")? || web_calls_left(tx, job).await? <= 0 {
        tools.retain(|tool| tool.app != WEB);
    }
    if !row.try_get::<bool, _>("may_go_on")? {
        tools.retain(|tool| tool.app != computer::APP);
    }
    Ok(tools)
}

async fn web_calls_left(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, job: Uuid) -> Result<i64, sqlx::Error> {
    let names: Vec<&str> = TOOLS.iter().filter(|tool| tool.app == WEB).map(|tool| tool.name.as_str()).collect();
    let used: i64 = sqlx::query_scalar("SELECT count(*) FROM tool_calls WHERE job_id = $1 AND tool = ANY($2)")
        .bind(job)
        .bind(names)
        .fetch_one(&mut **tx)
        .await?;
    Ok(MOST_WEB_CALLS - used)
}

async fn all_it_was_told(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, job: Uuid) -> Result<String, sqlx::Error> {
    sqlx::query_scalar(
        "SELECT concat_ws(' ', task, (SELECT string_agg(result, ' ') FROM tool_calls WHERE job_id = $1),
         (SELECT string_agg(data->>'text', ' ') FROM events WHERE job_id = $1 AND kind = 'changed')) FROM jobs WHERE id = $1",
    )
    .bind(job)
    .fetch_one(&mut **tx)
    .await
}

pub async fn run(app: App, user: User, job: Uuid, call: Call) -> Result<Outcome, Error> {
    let name = (job, call.call.clone());
    if !app.running.lock().unwrap().insert(name.clone()) {
        return Err(Error::StillRunning);
    }
    let outcome = check_and_run(&app, &user, job, call).await;
    app.running.lock().unwrap().remove(&name);
    outcome
}

async fn check_and_run(app: &App, user: &User, job: Uuid, call: Call) -> Result<Outcome, Error> {
    let mut tx = jobs::open(app, user).await?;
    jobs::still_active(&mut tx, job).await?;
    let wish = sqlx::query("SELECT apps, may_send FROM jobs WHERE id = $1").bind(job).fetch_one(&mut *tx).await?;
    let known = allowed(&wish.try_get::<Vec<String>, _>("apps")?, wish.try_get("may_send")?);
    let Some(tool) = known.into_iter().find(|tool| tool.name == call.tool) else {
        return Ok(Outcome { state: "failed", result: format!("This job may not use {}.", call.tool) });
    };

    let before = sqlx::query("SELECT tool, args, state, result FROM tool_calls WHERE job_id = $1 AND call = $2")
        .bind(job)
        .bind(&call.call)
        .fetch_optional(&mut *tx)
        .await?;
    let args = match before {
        None => {
            if tool.app == WEB && web_calls_left(&mut tx, job).await? <= 0 {
                return Ok(Outcome { state: "failed", result: "Every web call of this job is used. Answer now with what you have.".into() });
            }
            if tool.app == computer::APP && !offered(&mut tx, job).await?.iter().any(|one| one.name == tool.name) {
                return Ok(Outcome { state: "failed", result: "The computer time of this job is used. Answer now with what you have.".into() });
            }
            let shown = if tool.app == computer::APP && tool.needs_yes {
                match computer::about_to_send(app, user, job, &call.args).await {
                    Ok(form) => form,
                    Err(failure) => return Ok(Outcome { state: "failed", result: failure.text }),
                }
            } else {
                call.args.clone()
            };
            let state = if tool.needs_yes { "asking" } else { "running" };
            sqlx::query("INSERT INTO tool_calls (job_id, call, tool, args, state) VALUES ($1, $2, $3, $4, $5)")
                .bind(job)
                .bind(&call.call)
                .bind(&tool.name)
                .bind(&call.args)
                .bind(state)
                .execute(&mut *tx)
                .await?;
            if tool.needs_yes {
                sqlx::query("UPDATE jobs SET state = 'waiting' WHERE id = $1").bind(job).execute(&mut *tx).await?;
                events::add(&mut tx, job, &format!("asking:{}", call.call), "asking", describe(&tool, &call.call, &shown)).await?;
                tx.commit().await?;
                return Ok(Outcome { state: "waiting", result: String::new() });
            }
            call.args
        }
        Some(row) => {
            let (state, result): (String, String) = (row.try_get("state")?, row.try_get("result")?);
            let args: Value = row.try_get("args")?;
            if row.try_get::<String, _>("tool")? != call.tool || args != call.args {
                return Err(Error::BadWish("this call id belongs to another action"));
            }
            match state.as_str() {
                "asking" => return Ok(Outcome { state: "waiting", result }),
                "refused" => return Ok(Outcome { state: "refused", result }),
                "done" => return Ok(Outcome { state: "done", result }),
                "failed" | "unknown" => return Ok(Outcome { state: "failed", result }),
                "running" if tool.needs_yes => {
                    tx.rollback().await?;
                    let failure = Failure::unsure("ROX stopped in the middle of this");
                    return write_down(app, user, job, &call.call, &tool, Err(failure), 0).await;
                }
                _ => args,
            }
        }
    };
    let approved: Option<Value> = sqlx::query_scalar("SELECT data->'args' FROM events WHERE job_id = $1 AND key = $2")
        .bind(job)
        .bind(format!("asking:{}", call.call))
        .fetch_optional(&mut *tx)
        .await?;
    set_state(&mut tx, job, &call.call, "running", "").await?;
    let started = describe(&tool, &call.call, approved.as_ref().unwrap_or(&args));
    events::add(&mut tx, job, &format!("tool_started:{}", call.call), "tool_started", started).await?;
    let seen = if tool.app == WEB { all_it_was_told(&mut tx, job).await? } else { String::new() };
    tx.commit().await?;

    let began = Instant::now();
    let answer = match tool.app.as_str() {
        WEB => app.web.run(&tool.name, &args, &seen).await,
        computer::APP => computer::run(app, user, job, &tool.name, &args, approved).await,
        _ => app.composio.run(user.id, &tool.name, &args).await,
    };
    write_down(app, user, job, &call.call, &tool, answer, began.elapsed().as_millis() as u64).await
}

async fn write_down(app: &App, user: &User, job: Uuid, call: &str, tool: &Tool, answer: Result<String, Failure>, ms: u64) -> Result<Outcome, Error> {
    let (state, result) = match answer {
        Ok(text) => ("done", text),
        Err(failure) if failure.unsure && tool.needs_yes => {
            ("unknown", format!("{}. It may or may not have happened. Do not repeat it: tell the user to check.", failure.text))
        }
        Err(failure) => ("failed", failure.text),
    };
    let shown: String = composio::cut(result.clone(), LONGEST_SHOWN);
    let kind = if state == "done" { "tool_done" } else { "tool_failed" };

    let mut tx = jobs::open(app, user).await?;
    set_state(&mut tx, job, call, state, &result).await?;
    let data = json!({ "call": call, "tool": tool.name, "ms": ms, "result": shown });
    events::add(&mut tx, job, &format!("tool_ended:{call}"), kind, data).await?;
    tx.commit().await?;
    Ok(Outcome { state: if state == "done" { "done" } else { "failed" }, result })
}

async fn set_state(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, job: Uuid, call: &str, state: &str, result: &str) -> Result<(), sqlx::Error> {
    sqlx::query("UPDATE tool_calls SET state = $3, result = $4 WHERE job_id = $1 AND call = $2")
        .bind(job)
        .bind(call)
        .bind(state)
        .bind(result)
        .execute(&mut **tx)
        .await?;
    Ok(())
}

fn describe(tool: &Tool, call: &str, args: &Value) -> Value {
    json!({ "call": call, "tool": tool.name, "app": tool.app, "doing": tool.doing, "args": args, "needs_yes": tool.needs_yes })
}
