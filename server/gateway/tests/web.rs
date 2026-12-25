//! Do the web tools find, merge and read pages, also when an engine is down? Fake engines answer.

use gateway::engines::Engine;
use gateway::web::Web;
use serde_json::{Value, json};
use wiremock::matchers::{body_partial_json, header, method, path, query_param};
use wiremock::{Mock, MockServer, ResponseTemplate};

struct Fake {
    tavily: MockServer,
    firecrawl: MockServer,
    hacker_news: MockServer,
}

impl Fake {
    async fn start() -> Self {
        Self { tavily: MockServer::start().await, firecrawl: MockServer::start().await, hacker_news: MockServer::start().await }
    }

    fn web(&self) -> Web {
        let engine = |server: &MockServer, key: &str| Engine { base: server.uri(), key: key.into() };
        Web::new(engine(&self.tavily, "t-key"), engine(&self.firecrawl, "f-key"), self.hacker_news.uri())
    }
}

async fn answers(server: &MockServer, at: &str, body: Value) {
    Mock::given(path(at)).respond_with(ResponseTemplate::new(200).set_body_json(body)).mount(server).await;
}

fn found(names: &[&str]) -> Vec<Value> {
    names.iter().map(|name| json!({ "url": format!("https://{name}.example/"), "title": name, "content": "short", "description": "short" })).collect()
}

#[tokio::test]
async fn pages_both_engines_agree_on_come_first_and_are_read() {
    let fake = Fake::start().await;
    Mock::given(path("/search"))
        .and(header("authorization", "Bearer t-key"))
        .respond_with(ResponseTemplate::new(200).set_body_json(json!({ "results": found(&["a", "b", "c", "both", "d"]) })))
        .mount(&fake.tavily)
        .await;
    answers(&fake.firecrawl, "/search", json!({ "data": { "web": found(&["x", "both"]) } })).await;
    answers(&fake.tavily, "/extract", json!({ "results": [{ "url": "https://both.example", "raw_content": "the long passage" }] })).await;
    answers(&fake.firecrawl, "/scrape", json!({ "data": { "markdown": "opened by the other engine" } })).await;

    let result = fake.web().run("web_search", &json!({ "question": "q", "searches": ["q"] }), "").await.ok().unwrap();
    assert!(result.starts_with("[1] both (date unknown)\nhttps://both.example/\nthe long passage"), "{result}");
    assert_eq!(result.matches("opened by the other engine").count(), 2);
    assert_eq!(result.matches("https://both.example").count(), 1);
}

#[tokio::test]
async fn one_engine_down_is_no_problem_but_two_are_a_failure() {
    let fake = Fake::start().await;
    Mock::given(method("POST")).respond_with(ResponseTemplate::new(432)).mount(&fake.tavily).await;
    let wish = json!({ "question": "q", "searches": "one line instead of a list" });
    let both_down = fake.web().run("web_search", &wish, "").await.err().unwrap();
    assert_eq!(both_down.text, "Tavily answered with code 432, Firecrawl answered with code 404");

    answers(&fake.firecrawl, "/search", json!({ "data": { "web": found(&["x"]) } })).await;
    let result = fake.web().run("web_search", &wish, "").await.ok().unwrap();
    assert!(result.contains("https://x.example/\nshort"), "{result}");
}

#[tokio::test]
async fn nothing_new_enough_gives_older_pages_and_says_so() {
    let fake = Fake::start().await;
    Mock::given(path("/search"))
        .and(body_partial_json(json!({ "time_range": "week" })))
        .respond_with(ResponseTemplate::new(200).set_body_json(json!({ "results": [] })))
        .with_priority(1)
        .mount(&fake.tavily)
        .await;
    answers(&fake.tavily, "/search", json!({ "results": found(&["old"]) })).await;
    let result = fake.web().run("web_search", &json!({ "question": "q", "searches": ["q"], "newest": "week" }), "").await.ok().unwrap();
    assert!(result.starts_with("Nothing that new was found") && result.contains("old.example"), "{result}");
}

#[tokio::test]
async fn hacker_news_is_asked_only_when_wanted() {
    let fake = Fake::start().await;
    answers(&fake.tavily, "/search", json!({ "results": found(&["a"]) })).await;
    let hit = json!({ "objectID": "7", "title": "Rust", "url": null, "points": 9, "num_comments": 4, "created_at": "2026-12-25" });
    Mock::given(path("/search"))
        .and(query_param("query", "rust"))
        .respond_with(ResponseTemplate::new(200).set_body_json(json!({ "hits": [hit] })))
        .expect(1)
        .mount(&fake.hacker_news)
        .await;
    let web = fake.web();
    web.run("web_search", &json!({ "question": "q", "searches": ["q"] }), "").await.ok().unwrap();
    let result = web.run("web_search", &json!({ "question": "q", "searches": ["q"], "hacker_news": "rust" }), "").await.ok().unwrap();
    assert!(result.contains("https://news.ycombinator.com/item?id=7\n9 points and 4 comments"), "{result}");
}

#[tokio::test]
async fn only_an_address_the_job_was_told_is_opened() {
    let fake = Fake::start().await;
    answers(&fake.tavily, "/extract", json!({ "results": [{ "url": "https://a.example/jobs", "raw_content": "open roles" }] })).await;
    let read = async |url: &str| fake.web().run("web_read", &json!({ "urls": [url], "question": "q" }), "[1] A\nhttps://a.example/jobs\n").await;
    assert!(read("https://a.example/jobs/").await.ok().unwrap().contains("open roles"));
    assert!(read("https://a.example/jobs?mail=secret").await.err().unwrap().text.starts_with("These addresses came from no search result"));
}
