//! Talks to Composio, which keeps the logins of the users' apps. Every call names one ROX user, so nobody reaches another's apps.

use reqwest::{Client, Method, RequestBuilder};
use serde::Deserialize;
use serde_json::{Value, json};
use uuid::Uuid;

pub const API: &str = "https://backend.composio.dev/api/v3.1";
const SETUP_NAME: &str = "ROX";

pub struct Composio {
    base: String,
    key: String,
    http: Client,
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
