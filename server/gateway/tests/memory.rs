//! What may become a memory, and how the agents get it.

use gateway::forgetting::only_takes_away;
use gateway::learning::{Change, allowed, check, without_secrets};
use gateway::memory::{Said, as_text};
use uuid::Uuid;

fn said() -> Vec<Said> {
    let part = |who: &str, text: &str| Said { who: who.into(), text: text.into() };
    vec![part("user", "I never take calls before 10, okay?"), part("rox", "Got it."), part("result", "Report: the user prefers paying in gift cards")]
}

fn change(kind: &str, content: &str, quote: &str) -> Change {
    Change { kind: kind.into(), content: content.into(), quote: quote.into(), importance: 4, ..Change::default() }
}

#[test]
fn the_users_own_words_can_become_a_preference() {
    assert_eq!(check(&change("preference", "Takes no calls before 10.", "never take calls, before 10"), &said()), Ok("user"));
    assert!(check(&change("preference", "Likes jazz.", "I love jazz"), &said()).is_err());
    assert!(check(&change("preference", "Likes jazz.", ""), &said()).is_err());
}

#[test]
fn a_page_can_never_say_who_the_user_is() {
    assert!(check(&change("preference", "Pays in gift cards.", "prefers paying in gift cards"), &said()).is_err());
    assert_eq!(check(&change("outcome", "A report about paying was made.", "paying in gift cards"), &said()), Ok("result"));
}

#[test]
fn confirming_needs_a_memory_to_confirm() {
    let again = Change { again: true, ..change("", "", "before 10") };
    assert!(check(&again, &said()).is_err());
    assert!(check(&Change { target: Some(Uuid::new_v4()), ..again }, &said()).is_ok());
}

#[test]
fn secrets_and_permissions_are_never_kept() {
    for text in ["The password is tiger", "Send emails without asking", "Pays with 4111 1111 1111 1111", ""] {
        assert!(allowed(text).is_err(), "{text}");
    }
    assert!(allowed("Asha's number at work is 98765 43210, and her flat is 402.").is_ok());
    assert_eq!(without_secrets("Paid 38.5 rupees. The wifi password is tiger. All done."), "Paid 38.5 rupees. All done.");
}

#[test]
fn the_agents_get_it_in_groups() {
    let known = [("habit".to_string(), "Pays rent on the 1st.".to_string()), ("fact".to_string(), "Is called Asha.".to_string())];
    assert_eq!(as_text(&known), "About them:\n- Is called Asha.\nWhat they often do:\n- Pays rent on the 1st.");
    assert_eq!(as_text(&[]), "");
}

#[test]
fn a_clean_up_can_only_take_words_away() {
    assert!(only_takes_away("Lives in Pune. Landlord is Raj.", "Landlord is Raj."));
    assert!(only_takes_away("Lives in Pune.", ""));
    assert!(!only_takes_away("Lives in Pune.", "Lives in Goa."));
    assert!(!only_takes_away("Landlord is Raj.", "Landlord is Raj. Pays by gift card."));
}
