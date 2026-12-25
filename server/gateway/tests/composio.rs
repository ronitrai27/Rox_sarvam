//! Does every call to Composio stay with one user? A fake Composio answers.

use gateway::composio::Composio;
use serde_json::json;
use uuid::Uuid;
use wiremock::matchers::{body_partial_json, header, method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

const USER: Uuid = Uuid::from_u128(7);

fn client(server: &MockServer) -> Composio {
    Composio::new(server.uri(), "secret".into())
}

fn answer(body: serde_json::Value) -> ResponseTemplate {
    ResponseTemplate::new(200).set_body_json(body)
}

#[tokio::test]
async fn it_lists_only_this_users_working_apps() {
    let server = MockServer::start().await;
    Mock::given(path("/connected_accounts"))
        .and(header("x-api-key", "secret"))
        .and(query_param("user_ids", USER.to_string()))
        .and(query_param("statuses", "ACTIVE"))
        .respond_with(answer(json!({ "items": [{ "id": "ca_1", "toolkit": { "slug": "gmail" } }] })))
        .expect(1)
        .mount(&server)
        .await;
    assert_eq!(client(&server).connected(USER).await.unwrap(), ["gmail"]);
}

#[tokio::test]
async fn the_first_connect_creates_our_setup_and_then_a_link_for_this_user() {
    let server = MockServer::start().await;
    let someone_elses = json!({ "items": [{ "id": "ac_other", "name": "Another" }] });
    Mock::given(method("GET")).and(path("/auth_configs")).respond_with(answer(someone_elses)).mount(&server).await;
    Mock::given(method("POST"))
        .and(path("/auth_configs"))
        .and(body_partial_json(json!({ "toolkit": { "slug": "gmail" }, "auth_config": { "credentials": { "scopes": "mail" } } })))
        .respond_with(answer(json!({ "auth_config": { "id": "ac_rox" } })))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(path("/connected_accounts/link"))
        .and(body_partial_json(json!({ "auth_config_id": "ac_rox", "user_id": USER, "callback_url": "http://web/home" })))
        .respond_with(answer(json!({ "redirect_url": "https://login.example" })))
        .expect(1)
        .mount(&server)
        .await;
    let url = client(&server).login_page(USER, "gmail", Some("mail"), "http://web/home").await.unwrap();
    assert_eq!(url, "https://login.example");
}

#[tokio::test]
async fn disconnect_removes_this_users_account_and_cancels_the_access() {
    let server = MockServer::start().await;
    Mock::given(method("GET"))
        .and(path("/connected_accounts"))
        .and(query_param("user_ids", USER.to_string()))
        .and(query_param("toolkit_slugs", "gmail"))
        .respond_with(answer(json!({ "items": [{ "id": "ca_1", "toolkit": { "slug": "gmail" } }] })))
        .mount(&server)
        .await;
    Mock::given(method("DELETE"))
        .and(path("/connected_accounts/ca_1"))
        .and(query_param("revoke_on_delete", "true"))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;
    client(&server).disconnect(USER, "gmail").await.unwrap();
}
