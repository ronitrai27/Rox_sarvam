//! Starts the gateway. Settings: BETTER_AUTH_URL, APP_DATABASE_URL, COMPOSIO_API_KEY, WORKER_KEY, and optionally
//! TAVILY_API_KEY and FIRECRAWL_API_KEY for web search, E2B_API_KEY for ROX's own computer, AUTH_KEYS_URL, VOICE_URL and GATEWAY_BIND.

use std::{env, error::Error, sync::Arc};

use gateway::composio::{self, Composio};
use gateway::engines::Engine;
use gateway::news::News;
use gateway::routes::{App, router};
use gateway::sandbox::{self, Sandboxes};
use gateway::token::TokenChecker;
use gateway::web::Web;
use sqlx::PgPool;
use tokio::net::TcpListener;

#[tokio::main]
async fn main() -> Result<(), Box<dyn Error>> {
    tracing_subscriber::fmt().init();

    let web_url = env::var("BETTER_AUTH_URL").map_err(|_| "BETTER_AUTH_URL is not set")?;
    let database_url = env::var("APP_DATABASE_URL").map_err(|_| "APP_DATABASE_URL is not set")?;
    let keys_url = env::var("AUTH_KEYS_URL").unwrap_or_else(|_| format!("{web_url}/api/auth/jwks"));
    let voice_url = env::var("VOICE_URL").unwrap_or_else(|_| "http://127.0.0.1:8090".into());
    let bind = env::var("GATEWAY_BIND").unwrap_or_else(|_| "127.0.0.1:8080".into());

    let composio_key = env::var("COMPOSIO_API_KEY").map_err(|_| "COMPOSIO_API_KEY is not set")?;

    let engine = |base: &str, key: &str| Engine { base: base.into(), key: env::var(key).unwrap_or_default() };
    let web = Web::new(
        engine("https://api.tavily.com", "TAVILY_API_KEY"),
        engine("https://api.firecrawl.dev/v2", "FIRECRAWL_API_KEY"),
        "https://hn.algolia.com/api/v1".into(),
    );

    let worker_key = env::var("WORKER_KEY").ok().filter(|key| key.len() >= 32).ok_or("WORKER_KEY needs at least 32 letters")?;

    let web_origin = web_url.parse()?;
    let app = App {
        tokens: Arc::new(TokenChecker::new(web_url.clone(), keys_url)),
        web_url,
        voice_url,
        composio: Arc::new(Composio::new(composio::API.into(), composio_key)),
        web: Arc::new(web),
        sandboxes: Arc::new(Sandboxes::new(sandbox::API.into(), sandbox::ADDRESS.into(), env::var("E2B_API_KEY").unwrap_or_default())),
        pool: PgPool::connect_lazy(&database_url)?,
        news: Arc::new(News::default()),
        worker_key,
        running: Default::default(),
    };
    let (news, pool) = (app.news.clone(), app.pool.clone());
    tokio::spawn(async move { news.run(pool).await });

    let listener = TcpListener::bind(&bind).await?;
    tracing::info!(%bind, "gateway listening");
    axum::serve(listener, router(app, web_origin)).await?;
    Ok(())
}
