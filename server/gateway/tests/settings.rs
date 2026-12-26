//! The settings as one text for the agents, their limits, and the cells of the CSV file.

use gateway::audit::cell;
use gateway::settings::{Settings, Skill};

fn skill(name: &str, on: bool) -> Skill {
    Skill { name: name.into(), instructions: "Keep it short.".into(), on }
}

#[test]
fn only_what_is_set_and_switched_on_reaches_the_agents() {
    assert_eq!(Settings::default().rules(), "");
    let rules = Settings { persona: "A calm coach".into(), skills: vec![skill("Emails", true), skill("Tweets", false)] }.rules();
    assert!(rules.contains("A calm coach") && rules.contains("Emails") && !rules.contains("Tweets"));
}

#[test]
fn a_skill_needs_a_name_and_there_is_a_limit() {
    assert!(Settings { persona: String::new(), skills: vec![skill("  ", true)] }.tidy().is_err());
    assert!(Settings { persona: "x".repeat(2001), skills: vec![] }.tidy().is_err());
    assert!(Settings { persona: String::new(), skills: (0..11).map(|_| skill("One", true)).collect() }.tidy().is_err());
    assert!(Settings { persona: " हिन्दी ".into(), skills: vec![skill("One", true)] }.tidy().is_ok());
}

#[test]
fn a_cell_is_never_a_formula() {
    assert_eq!(cell("say \"hi\", now"), "\"say \"\"hi\"\", now\"");
    assert_eq!(cell("=HYPERLINK(1)"), "\"'=HYPERLINK(1)\"");
}
