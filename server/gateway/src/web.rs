//! The agents' web tools. A search asks several engines at once, puts the pages most of them agree on first, and reads the best ones.
//!
//! Tavily answers every search. Firecrawl gives a second opinion on the first one, and takes over whatever Tavily could not find or open.
//! A page scores for its place in every list (reciprocal rank fusion), so what several searches agree on comes first. Only an address the
//! job was told before may be opened, so no made-up address and none that carries the user's data away.

use std::cmp::Ordering;

use futures_util::future::{join, join_all};
use reqwest::Client;
use serde_json::Value;

use crate::composio::Failure;
use crate::engines::{Engine, Engines, Newest, Page};

const MOST_SEARCHES: usize = 3;
const MOST_PAGES: usize = 3;
const MOST_SOURCES: usize = 8;
const LONGEST_SEARCH: usize = 380;
const LONGEST_SNIPPET: usize = 450;
const LONGEST_READ_IN_SEARCH: usize = 2000;
const LONGEST_READ: usize = 3500;

pub struct Web {
    engines: Engines,
}

impl Web {
    pub fn new(tavily: Engine, firecrawl: Engine, hacker_news: String) -> Self {
        Self { engines: Engines { http: Client::new(), tavily, firecrawl, hacker_news } }
    }

    pub async fn run(&self, tool: &str, args: &Value, seen: &str) -> Result<String, Failure> {
        match tool {
            "web_search" => self.search(args).await,
            "web_read" => self.read(args, seen).await,
            _ => Err(failure("There is no such web tool")),
        }
    }

    async fn search(&self, args: &Value) -> Result<String, Failure> {
        let mut searches = lines(&args["searches"]);
        let question = args["question"].as_str().map(str::to_owned).unwrap_or_else(|| searches.join(". "));
        if searches.is_empty() && !question.is_empty() {
            searches.push(question.clone());
        }
        if searches.is_empty() {
            return Err(failure("Give a question and a list of searches"));
        }
        searches.truncate(MOST_SEARCHES);
        let hacker_news = args["hacker_news"].as_str().map(str::trim).filter(|words| !words.is_empty());
        let newest = args["newest"].as_str().and_then(Newest::from);

        let (mut sources, mut problems) = self.look_up(&searches, hacker_news, newest).await;
        let mut note = String::new();
        if sources.is_empty() && newest.is_some() {
            (sources, problems) = self.look_up(&searches, hacker_news, None).await;
            note = "Nothing that new was found, so these pages can be older. Check their dates.\n\n".into();
        }
        if sources.is_empty() {
            return match problems.is_empty() {
                true => Ok("No page was found. Search again with fewer or other words.".into()),
                false => Err(failure(&problems.join(", "))),
            };
        }
        sources.truncate(MOST_SOURCES);

        let best: Vec<String> = sources.iter().take(MOST_PAGES).map(|page| page.url.clone()).collect();
        let (opened, _) = self.open(&best, &question).await;
        let shown = sources.into_iter().map(|source| match opened.iter().find(|page| same(&page.url, &source.url)) {
            Some(page) => show(&source, &page.text, LONGEST_READ_IN_SEARCH),
            None => show(&source, &source.text, LONGEST_SNIPPET),
        });
        Ok(note + &numbered(shown))
    }

    async fn read(&self, args: &Value, seen: &str) -> Result<String, Failure> {
        let (mut urls, unknown): (Vec<_>, Vec<_>) = lines(&args["urls"]).into_iter().partition(|url| seen.contains(bare(url)));
        if urls.is_empty() {
            return Err(failure("These addresses came from no search result. Copy an address exactly, or search first"));
        }
        urls.truncate(MOST_PAGES);
        let (pages, mut problems) = self.open(&urls, args["question"].as_str().unwrap_or_default()).await;
        problems.extend(unknown.iter().map(|url| format!("{url} came from no search result, so it was not opened")));
        if pages.is_empty() {
            return Err(failure(&problems.join(", ")));
        }
        let shown = numbered(pages.iter().map(|page| show(page, &page.text, LONGEST_READ)));
        Ok(if problems.is_empty() { shown } else { format!("{shown}\n\nNot opened: {}", problems.join(", ")) })
    }

    async fn look_up(&self, searches: &[String], hacker_news: Option<&str>, newest: Option<Newest>) -> (Vec<Page>, Vec<String>) {
        let web = join_all(searches.iter().enumerate().map(|(place, words)| self.look_up_one(words, place == 0, newest)));
        let news = async {
            match hacker_news {
                Some(words) => vec![self.engines.hacker_news_search(words, newest).await],
                None => vec![],
            }
        };
        let (web, news) = join(web, news).await;

        let (mut lists, mut problems) = (vec![], vec![]);
        for answer in web.into_iter().flatten().chain(news) {
            match answer {
                Ok(pages) => lists.push(pages),
                Err(problem) => {
                    tracing::warn!(problem, "a search engine did not answer");
                    problems.push(problem);
                }
            }
        }
        (merge(lists), problems)
    }

    async fn look_up_one(&self, words: &str, two_opinions: bool, newest: Option<Newest>) -> Vec<Result<Vec<Page>, String>> {
        let words = &start(words, LONGEST_SEARCH);
        if two_opinions {
            let both = join(self.engines.tavily_search(words, newest), self.engines.firecrawl_search(words, newest)).await;
            return vec![both.0, both.1];
        }
        let first = self.engines.tavily_search(words, newest).await;
        if first.as_ref().is_ok_and(|pages| !pages.is_empty()) {
            return vec![first];
        }
        vec![first, self.engines.firecrawl_search(words, newest).await]
    }

    async fn open(&self, urls: &[String], question: &str) -> (Vec<Page>, Vec<String>) {
        let mut pages = self.engines.tavily_read(urls, question).await.unwrap_or_default();
        pages.retain(|page| !page.text.is_empty());
        let closed = urls.iter().filter(|url| !pages.iter().any(|page| same(&page.url, url)));
        let second_try = join_all(closed.map(|url| async move {
            self.engines.firecrawl_read(url, question).await.map_err(|why| format!("{url} ({why})"))
        }));
        let mut problems = vec![];
        for answer in second_try.await {
            match answer {
                Ok(page) => pages.push(page),
                Err(problem) => problems.push(problem),
            }
        }
        (pages, problems)
    }
}

fn merge(lists: Vec<Vec<Page>>) -> Vec<Page> {
    let mut ranked: Vec<(f64, Page)> = vec![];
    for (place, page) in lists.into_iter().flat_map(|list| list.into_iter().enumerate()) {
        let score = 1.0 / (60 + place) as f64;
        match ranked.iter_mut().find(|(_, known)| same(&known.url, &page.url)) {
            None => ranked.push((score, page)),
            Some((total, known)) => {
                *total += score;
                if page.text.len() > known.text.len() {
                    known.text = page.text;
                }
                if known.date.is_empty() {
                    known.date = page.date;
                }
            }
        }
    }
    ranked.sort_by(|one, other| other.0.partial_cmp(&one.0).unwrap_or(Ordering::Equal));
    ranked.into_iter().map(|(_, page)| page).collect()
}

fn lines(value: &Value) -> Vec<String> {
    let found: Vec<String> = match value {
        Value::String(text) => match serde_json::from_str::<Vec<String>>(text) {
            Ok(list) => list,
            Err(_) => vec![text.clone()],
        },
        Value::Array(items) => items.iter().filter_map(Value::as_str).map(str::to_owned).collect(),
        _ => vec![],
    };
    found.into_iter().map(|line| line.trim().to_owned()).filter(|line| !line.is_empty()).collect()
}

fn bare(url: &str) -> &str {
    let url = url.split_once("://").map_or(url, |(_, rest)| rest);
    let url = url.strip_prefix("www.").unwrap_or(url);
    url.split('#').next().unwrap_or(url).trim_end_matches('/')
}

fn same(one: &str, other: &str) -> bool {
    bare(one) == bare(other)
}

fn show(page: &Page, text: &str, longest: usize) -> String {
    let date = if page.date.is_empty() { "date unknown" } else { &page.date };
    format!("{} ({date})\n{}\n{}", page.title, page.url, start(text, longest))
}

fn numbered(sources: impl Iterator<Item = String>) -> String {
    sources.enumerate().map(|(place, source)| format!("[{}] {source}", place + 1)).collect::<Vec<_>>().join("\n\n")
}

fn start(text: &str, longest: usize) -> String {
    text.chars().take(longest).collect()
}

fn failure(text: &str) -> Failure {
    Failure { text: text.into(), unsure: false }
}
