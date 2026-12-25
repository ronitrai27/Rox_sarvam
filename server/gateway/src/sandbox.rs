//! Talks to E2B, where ROX's computers run. A computer that nobody uses for ten minutes sleeps, and `wake` brings it back as it was.

use std::time::Duration;

use reqwest::{Client, Method, RequestBuilder, StatusCode};
use serde::Deserialize;
use serde_json::{Value, json};

use crate::composio::Failure;

pub const API: &str = "https://api.e2b.app";
pub const ADDRESS: &str = "https://{port}-{id}.e2b.app";
const IMAGE: &str = "rox-computer";
const SLEEPS_AFTER_S: u32 = 600;
const KEPT_ASLEEP_S: u32 = 86_400;
const LONGEST_STEP: Duration = Duration::from_secs(50);
const HANDS: &str = "7000";
const SCREEN: &str = "6080";

pub struct Sandboxes {
    api: String,
    address: String,
    key: String,
    http: Client,
}

pub struct Computer {
    pub sandbox: String,
    pub key: String,
    pub look: String,
}

#[derive(Deserialize)]
struct Created {
    #[serde(rename = "sandboxID")]
    id: String,
}

impl Sandboxes {
    pub fn new(api: String, address: String, key: String) -> Self {
        Self { api, address, key, http: Client::new() }
    }

    pub async fn create(&self, key: String, look: String) -> Result<Computer, Failure> {
        if self.key.is_empty() {
            return Err(failure("ROX has no computer yet: E2B_API_KEY is missing"));
        }
        let wish = json!({
            "templateID": IMAGE,
            "timeout": SLEEPS_AFTER_S,
            "autoPause": true,
            "pausedRetentionSeconds": KEPT_ASLEEP_S,
            "network": { "allowPublicTraffic": true },
        });
        let answer = self.request(Method::POST, "v2/sandboxes").json(&wish).send().await.map_err(|_| failure("The computer could not be started"))?;
        if answer.status() == StatusCode::TOO_MANY_REQUESTS {
            return Err(failure("Every computer is busy right now"));
        }
        let created: Result<Created, _> = async { answer.error_for_status()?.json().await }.await;
        let computer = Computer { sandbox: created.map_err(|_| failure("The computer could not be started"))?.id, key, look };
        let start = json!({ "key": computer.key, "look": computer.look });
        if self.hands(&computer, Method::POST, "start").json(&start).send().await.and_then(|answer| answer.error_for_status()).is_err() {
            let _ = self.kill(&computer.sandbox).await;
            return Err(failure("The computer started, but did not react"));
        }
        Ok(computer)
    }

    pub async fn wake(&self, computer: &Computer) -> reqwest::Result<bool> {
        let request = self.request(Method::POST, &format!("v2/sandboxes/{}/connect", computer.sandbox));
        let answer = request.json(&json!({ "timeout": SLEEPS_AFTER_S })).send().await?;
        if answer.status() == StatusCode::NOT_FOUND {
            return Ok(false);
        }
        answer.error_for_status().map(|_| true)
    }

    pub async fn act(&self, computer: &Computer, wish: &Value) -> Result<Value, Failure> {
        let answer = self.hands(computer, Method::POST, "do").json(wish).send().await;
        let answer = answer.and_then(|answer| answer.error_for_status()).map_err(|_| Failure::unsure("The computer did not answer"))?;
        answer.json().await.map_err(|_| Failure::unsure("The computer's answer could not be read"))
    }

    pub async fn picture(&self, computer: &Computer) -> reqwest::Result<Vec<u8>> {
        let answer = self.hands(computer, Method::GET, "picture").send().await?.error_for_status()?;
        Ok(answer.bytes().await?.to_vec())
    }

    pub async fn kill(&self, sandbox: &str) -> reqwest::Result<()> {
        let answer = self.request(Method::DELETE, &format!("sandboxes/{sandbox}")).send().await?;
        if answer.status() == StatusCode::NOT_FOUND { Ok(()) } else { answer.error_for_status().map(|_| ()) }
    }

    pub fn live_view(&self, computer: &Computer) -> String {
        format!("{}/live.html#{}", self.at(computer, SCREEN), computer.look)
    }

    fn at(&self, computer: &Computer, port: &str) -> String {
        self.address.replace("{port}", port).replace("{id}", &computer.sandbox)
    }

    fn hands(&self, computer: &Computer, method: Method, path: &str) -> RequestBuilder {
        let address = format!("{}/{path}", self.at(computer, HANDS));
        self.http.request(method, address).header("x-key", &computer.key).timeout(LONGEST_STEP)
    }

    fn request(&self, method: Method, path: &str) -> RequestBuilder {
        self.http.request(method, format!("{}/{path}", self.api)).header("X-API-Key", &self.key).timeout(Duration::from_secs(20))
    }
}

pub fn failure(text: &str) -> Failure {
    Failure { text: text.into(), unsure: false }
}
