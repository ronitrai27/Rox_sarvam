//! Wakes up whoever waits for something new in the database: the open pages, and the worker. Also knows if a worker is there.

use std::sync::Mutex;
use std::time::{Duration, Instant};

use sqlx::{PgPool, postgres::PgListener};
use tokio::sync::broadcast::{self, Receiver, Sender};
use tokio::time::{sleep, timeout};

const EVERYONE: &str = "everyone";
const WORKER_IS_GONE_AFTER: Duration = Duration::from_secs(12);

pub struct News {
    sender: Sender<String>,
    worker_seen: Mutex<Option<Instant>>,
}

impl Default for News {
    fn default() -> Self {
        Self { sender: broadcast::channel(256).0, worker_seen: Mutex::new(None) }
    }
}

impl News {
    pub fn subscribe(&self) -> Receiver<String> {
        self.sender.subscribe()
    }

    pub fn worker_was_here(&self) {
        *self.worker_seen.lock().unwrap() = Some(Instant::now());
    }

    pub fn worker_awake(&self) -> bool {
        self.worker_seen.lock().unwrap().is_some_and(|seen| seen.elapsed() < WORKER_IS_GONE_AFTER)
    }

    pub async fn run(&self, pool: PgPool) {
        loop {
            if let Err(error) = self.listen(&pool).await {
                tracing::warn!(%error, "not listening to the database, trying again");
            }
            sleep(Duration::from_secs(1)).await;
        }
    }

    async fn listen(&self, pool: &PgPool) -> Result<(), sqlx::Error> {
        let mut listener = PgListener::connect_with(pool).await?;
        listener.listen("rox").await?;
        let _ = self.sender.send(EVERYONE.into());
        while let Some(news) = listener.try_recv().await? {
            let _ = self.sender.send(news.payload().into());
        }
        Ok(())
    }
}

pub async fn wait_for(name: &str, news: &mut Receiver<String>, longest: Duration) {
    let _ = timeout(longest, async {
        while let Ok(heard) = news.recv().await {
            if heard == name || heard == EVERYONE {
                break;
            }
        }
    })
    .await;
}
