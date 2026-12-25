//! Does ROX's computer start locked with its own key, sleep instead of dying, and go away? A fake E2B answers.

use gateway::sandbox::{Computer, Sandboxes};
use serde_json::json;
use wiremock::matchers::{body_partial_json, header, method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

fn sandboxes(server: &MockServer, key: &str) -> Sandboxes {
    Sandboxes::new(server.uri(), format!("{}/{{port}}/{{id}}", server.uri()), key.into())
}

fn computer() -> Computer {
    Computer { sandbox: "box".into(), key: "k".into(), look: "l".into() }
}

#[tokio::test]
async fn a_new_computer_sleeps_when_unused_and_gets_its_key_first() {
    let server = MockServer::start().await;
    Mock::given(method("POST"))
        .and(path("/v2/sandboxes"))
        .and(header("x-api-key", "e2b"))
        .and(body_partial_json(json!({ "autoPause": true, "templateID": "rox-computer" })))
        .respond_with(ResponseTemplate::new(201).set_body_json(json!({ "sandboxID": "box" })))
        .expect(1)
        .mount(&server)
        .await;
    Mock::given(path("/7000/box/start"))
        .and(body_partial_json(json!({ "key": "k", "look": "l" })))
        .respond_with(ResponseTemplate::new(200))
        .expect(1)
        .mount(&server)
        .await;
    let made = sandboxes(&server, "e2b").create("k".into(), "l".into()).await.ok().unwrap();
    assert_eq!(sandboxes(&server, "e2b").live_view(&made), format!("{}/6080/box/live.html#l", server.uri()));
}

#[tokio::test]
async fn a_computer_that_does_not_react_is_deleted() {
    let server = MockServer::start().await;
    Mock::given(path("/v2/sandboxes")).respond_with(ResponseTemplate::new(201).set_body_json(json!({ "sandboxID": "box" }))).mount(&server).await;
    Mock::given(path("/7000/box/start")).respond_with(ResponseTemplate::new(502)).mount(&server).await;
    Mock::given(method("DELETE")).and(path("/sandboxes/box")).respond_with(ResponseTemplate::new(204)).expect(1).mount(&server).await;
    assert!(sandboxes(&server, "e2b").create("k".into(), "l".into()).await.is_err());
}

#[tokio::test]
async fn no_key_and_no_free_computer_are_said_plainly() {
    let server = MockServer::start().await;
    Mock::given(path("/v2/sandboxes")).respond_with(ResponseTemplate::new(429)).mount(&server).await;
    let missing = sandboxes(&server, "").create("k".into(), "l".into()).await.err().unwrap();
    assert!(missing.text.contains("E2B_API_KEY") && !missing.unsure);
    let busy = sandboxes(&server, "e2b").create("k".into(), "l".into()).await.err().unwrap();
    assert!(busy.text.contains("busy"));
}

#[tokio::test]
async fn waking_a_deleted_computer_says_it_is_gone_and_a_lost_answer_is_unsure() {
    let server = MockServer::start().await;
    Mock::given(path("/v2/sandboxes/box/connect")).respond_with(ResponseTemplate::new(404)).mount(&server).await;
    Mock::given(path("/7000/box/do")).respond_with(ResponseTemplate::new(502)).mount(&server).await;
    let sandboxes = sandboxes(&server, "e2b");
    assert!(!sandboxes.wake(&computer()).await.unwrap());
    assert!(sandboxes.act(&computer(), &json!({})).await.err().unwrap().unsure);
    assert!(sandboxes.kill("box").await.is_ok());
}
