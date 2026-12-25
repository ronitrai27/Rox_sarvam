//! Talks to Composio, which keeps the logins of the users' apps. Every call names one ROX user, so nobody reaches another's apps.

use std::time::Duration;

use reqwest::{Client, Method, RequestBuilder};
use serde::Deserialize;
use serde_json::{Map, Value, json};
use uuid::Uuid;

pub const API: &str = "https://backend.composio.dev/api/v3.1";
const SETUP_NAME: &str = "ROX";
const LONGEST_RUN: Duration = Duration::from_secs(60);
const LONGEST_TEXT: usize = 700;
const LONGEST_RESULT: usize = 12_000;
const MOST_NUMBERS: usize = 10;

pub struct Composio {
    base: String,
    key: String,
    http: Client,
}

pub struct Failure {
    pub text: String,
    pub unsure: bool,
}

impl Failure {
    pub fn unsure(text: &str) -> Self {
        Self { text: text.into(), unsure: true }
    }
}

#[derive(Deserialize)]
struct List<T> {
    items: Vec<T>,
}

#[derive(Deserialize)]
struct Account {
    id: String,
    toolkit: Toolkit,
}

#[derive(Deserialize)]
struct Toolkit {
    slug: String,
}

#[derive(Deserialize)]
struct Setup {
    id: String,
    name: String,
}

#[derive(Deserialize)]
struct NewSetup {
    auth_config: SetupId,
}

#[derive(Deserialize)]
struct SetupId {
    id: String,
}

#[derive(Deserialize)]
struct Link {
    redirect_url: String,
}

impl Composio {
    pub fn new(base: String, key: String) -> Self {
        Self { base, key, http: Client::new() }
    }

    pub async fn connected(&self, user: Uuid) -> reqwest::Result<Vec<String>> {
        let accounts = self.accounts(&[("user_ids", user.to_string()), ("statuses", "ACTIVE".into())]).await?;
        Ok(accounts.into_iter().map(|account| account.toolkit.slug).collect())
    }

    pub async fn login_page(&self, user: Uuid, app: &str, scopes: Option<&str>, come_back_to: &str) -> reqwest::Result<String> {
        let setup = match self.find_setup(app).await? {
            Some(id) => id,
            None => self.create_setup(app, scopes).await?,
        };
        let wish = json!({ "auth_config_id": setup, "user_id": user, "callback_url": come_back_to });
        let link: Link = self.send(self.request(Method::POST, "connected_accounts/link").json(&wish)).await?;
        Ok(link.redirect_url)
    }

    pub async fn disconnect(&self, user: Uuid, app: &str) -> reqwest::Result<()> {
        for account in self.accounts(&[("user_ids", user.to_string()), ("toolkit_slugs", app.into())]).await? {
            let request = self.request(Method::DELETE, &format!("connected_accounts/{}", account.id));
            request.query(&[("revoke_on_delete", "true")]).send().await?.error_for_status()?;
        }
        Ok(())
    }

    pub async fn run(&self, user: Uuid, tool: &str, args: &Value) -> Result<String, Failure> {
        let wish = json!({ "user_id": user, "version": "latest", "arguments": args });
        let request = self.request(Method::POST, &format!("tools/execute/{tool}")).timeout(LONGEST_RUN).json(&wish);
        let answer = request.send().await.map_err(|error| Failure {
            text: if error.is_timeout() { "The app did not answer in 60 seconds" } else { "The app could not be reached" }.into(),
            unsure: !error.is_connect(),
        })?;
        let status = answer.status();
        let body: Value = answer.json().await.map_err(|_| Failure::unsure("The app's answer could not be read"))?;

        if status.is_success() && body["successful"].as_bool() != Some(false) {
            return Ok(cut(shorten(&body["data"]).to_string(), LONGEST_RESULT));
        }
        let why = [&body["error"]["message"], &body["error"], &body["data"]["message"]].into_iter().find_map(Value::as_str);
        let text = format!("{} (code {})", why.unwrap_or("The app gave no reason"), status.as_u16());
        Err(Failure { text, unsure: status.is_server_error() })
    }

    async fn accounts(&self, filter: &[(&str, String)]) -> reqwest::Result<Vec<Account>> {
        let request = self.request(Method::GET, "connected_accounts").query(filter).query(&[("limit", "100")]);
        Ok(self.send::<List<Account>>(request).await?.items)
    }

    async fn find_setup(&self, app: &str) -> reqwest::Result<Option<String>> {
        let request = self.request(Method::GET, "auth_configs").query(&[("toolkit_slug", app)]);
        let setups: List<Setup> = self.send(request).await?;
        Ok(setups.items.into_iter().find(|setup| setup.name == SETUP_NAME).map(|setup| setup.id))
    }

    async fn create_setup(&self, app: &str, scopes: Option<&str>) -> reqwest::Result<String> {
        let credentials = scopes.map_or(json!({}), |scopes| json!({ "scopes": scopes }));
        let wish: Value = json!({
            "toolkit": { "slug": app },
            "auth_config": { "type": "use_composio_managed_auth", "name": SETUP_NAME, "credentials": credentials },
        });
        let created: NewSetup = self.send(self.request(Method::POST, "auth_configs").json(&wish)).await?;
        Ok(created.auth_config.id)
    }

    fn request(&self, method: Method, path: &str) -> RequestBuilder {
        self.http.request(method, format!("{}/{path}", self.base)).header("x-api-key", &self.key)
    }

    async fn send<T: for<'a> Deserialize<'a>>(&self, request: RequestBuilder) -> reqwest::Result<T> {
        request.send().await?.error_for_status()?.json().await
    }
}

pub fn cut(text: String, longest: usize) -> String {
    let length = text.chars().count();
    if length <= longest {
        return text;
    }
    let start: String = text.chars().take(longest).collect();
    format!("{start}\n[Cut here: {} more characters are not shown. Ask for fewer or smaller results to see everything.]", length - longest)
}

fn shorten(value: &Value) -> Value {
    match value {
        Value::String(text) => text.chars().take(LONGEST_TEXT).collect::<String>().into(),
        Value::Array(items) if items.len() > MOST_NUMBERS && items.iter().all(Value::is_number) => format!("{} numbers, left out", items.len()).into(),
        Value::Array(items) => items.iter().map(shorten).collect(),
        Value::Object(fields) => {
            let useful = fields.iter().filter(|(name, field)| *name != "payload" && !name.starts_with('_') && !field.is_null() && *field != "");
            useful.map(|(name, field)| (name.clone(), shorten(field))).collect::<Map<_, _>>().into()
        }
        other => other.clone(),
    }
}
