//! The search engines behind the web tools: Tavily, Firecrawl and Hacker News. Each answer becomes the same simple list of pages.

use std::time::{Duration, SystemTime, UNIX_EPOCH};

use reqwest::{Client, RequestBuilder};
use serde_json::{Value, json};

const SEARCH_TIME: Duration = Duration::from_secs(12);
const READ_TIME: Duration = Duration::from_secs(12);
const RESULTS: usize = 8;
const PASSAGES: usize = 5;

pub struct Engine {
    pub base: String,
    pub key: String,
}

pub struct Engines {
    pub http: Client,
    pub tavily: Engine,
    pub firecrawl: Engine,
    pub hacker_news: String,
}

#[derive(Clone, Default)]
pub struct Page {
    pub url: String,
    pub title: String,
    pub date: String,
    pub text: String,
}

#[derive(Clone, Copy)]
pub enum Newest {
    Day,
    Week,
    Month,
    Year,
}

impl Newest {
    pub fn from(name: &str) -> Option<Self> {
        match name {
            "day" => Some(Self::Day),
            "week" => Some(Self::Week),
            "month" => Some(Self::Month),
            "year" => Some(Self::Year),
            _ => None,
        }
    }

    fn name(self) -> &'static str {
        match self {
            Self::Day => "day",
            Self::Week => "week",
            Self::Month => "month",
            Self::Year => "year",
        }
    }

    fn days(self) -> u64 {
        match self {
            Self::Day => 1,
            Self::Week => 7,
            Self::Month => 31,
            Self::Year => 366,
        }
    }
}

type Pages = Result<Vec<Page>, String>;

impl Engines {
    pub async fn tavily_search(&self, words: &str, newest: Option<Newest>) -> Pages {
        let mut wish = json!({ "query": words, "max_results": RESULTS, "include_published_date": true });
        if let Some(newest) = newest {
            wish["time_range"] = newest.name().into();
        }
        let answer = ask("Tavily", post(&self.http, &self.tavily, "search", &wish).timeout(SEARCH_TIME)).await?;
        Ok(pages(&answer["results"], "content", "published_date"))
    }

    pub async fn firecrawl_search(&self, words: &str, newest: Option<Newest>) -> Pages {
        let mut wish = json!({ "query": words, "limit": RESULTS, "sources": ["web"] });
        if let Some(newest) = newest {
            wish["tbs"] = format!("qdr:{}", &newest.name()[..1]).into();
        }
        let answer = ask("Firecrawl", post(&self.http, &self.firecrawl, "search", &wish).timeout(SEARCH_TIME)).await?;
        Ok(pages(&answer["data"]["web"], "description", "date"))
    }

    pub async fn hacker_news_search(&self, words: &str, newest: Option<Newest>) -> Pages {
        let front_page = words == "front_page";
        let mut asked = vec![("hitsPerPage", RESULTS.to_string()), ("tags", if front_page { "front_page" } else { "story" }.into())];
        if !front_page {
            asked.extend([("query", words.into()), ("removeWordsIfNoResults", "allOptional".into())]);
            if let Some(newest) = newest {
                let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs();
                asked.push(("numericFilters", format!("created_at_i>{}", now - newest.days() * 86_400)));
            }
        }
        let request = self.http.get(format!("{}/search", self.hacker_news)).query(&asked).timeout(SEARCH_TIME);
        let answer = ask("Hacker News", request).await?;
        Ok(list(&answer["hits"]).map(story).collect())
    }

    pub async fn tavily_read(&self, urls: &[String], question: &str) -> Pages {
        let wish = json!({ "urls": urls, "query": question, "chunks_per_source": PASSAGES, "include_published_date": true });
        let answer = ask("Tavily", post(&self.http, &self.tavily, "extract", &wish).timeout(READ_TIME)).await?;
        Ok(pages(&answer["results"], "raw_content", "published_date"))
    }

    pub async fn firecrawl_read(&self, url: &str, question: &str) -> Result<Page, String> {
        let wish = json!({
            "url": url,
            "formats": ["markdown", { "type": "highlights", "query": question, "maxCharacters": 4000 }],
            "timeout": READ_TIME.as_millis() as u64 - 2000,
            "timeoutBehavior": "return-partial",
        });
        let answer = ask("Firecrawl", post(&self.http, &self.firecrawl, "scrape", &wish).timeout(READ_TIME)).await?;
        let data = &answer["data"];
        let text = [text(&data["highlights"]), text(&data["markdown"])].into_iter().find(|text| !text.is_empty());
        Ok(Page { url: url.into(), title: text_of(data, "/metadata/title"), date: String::new(), text: text.ok_or("the page is empty")? })
    }
}

fn post(http: &Client, engine: &Engine, path: &str, wish: &Value) -> RequestBuilder {
    http.post(format!("{}/{path}", engine.base)).bearer_auth(&engine.key).json(wish)
}

async fn ask(name: &str, request: RequestBuilder) -> Result<Value, String> {
    let answer = request.send().await.map_err(|error| {
        format!("{name} {}", if error.is_timeout() { "took too long" } else { "could not be reached" })
    })?;
    if !answer.status().is_success() {
        return Err(format!("{name} answered with code {}", answer.status().as_u16()));
    }
    answer.json().await.map_err(|_| format!("{name} sent an answer that could not be read"))
}

fn pages(items: &Value, text_field: &str, date_field: &str) -> Vec<Page> {
    let pages = list(items).map(|item| Page {
        url: text(&item["url"]),
        title: text(&item["title"]),
        date: text(&item[date_field]),
        text: text(&item[text_field]),
    });
    pages.filter(|page| !page.url.is_empty()).collect()
}

fn story(item: &Value) -> Page {
    let discussion = format!("https://news.ycombinator.com/item?id={}", text(&item["objectID"]));
    let link = text(&item["url"]);
    let numbers = format!("{} points and {} comments on Hacker News. Discussion: {discussion}", item["points"], item["num_comments"]);
    Page {
        url: if link.is_empty() { discussion } else { link },
        title: text(&item["title"]),
        date: text(&item["created_at"]),
        text: format!("{numbers} {}", text(&item["story_text"])),
    }
}

fn list(items: &Value) -> impl Iterator<Item = &Value> {
    items.as_array().into_iter().flatten()
}

fn text(value: &Value) -> String {
    value.as_str().unwrap_or_default().split_whitespace().collect::<Vec<_>>().join(" ")
}

fn text_of(value: &Value, path: &str) -> String {
    value.pointer(path).map(text).unwrap_or_default()
}
