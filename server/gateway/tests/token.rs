//! Can anyone get in with a token they should not have? A fake web app serves the public key.

use std::time::{SystemTime, UNIX_EPOCH};

use base64::{Engine, prelude::BASE64_URL_SAFE_NO_PAD};
use gateway::{token::TokenChecker, user::User};
use jsonwebtoken::{Algorithm, EncodingKey, Header, encode};
use ring::signature::{Ed25519KeyPair, KeyPair};
use serde_json::{Value, json};
use uuid::Uuid;
use wiremock::matchers::path;
use wiremock::{Mock, MockServer, ResponseTemplate};

const USER_ID: Uuid = Uuid::from_u128(1);

struct Key {
    private: EncodingKey,
    public: String,
}

fn new_key() -> Key {
    let pkcs8 = Ed25519KeyPair::generate_pkcs8(&ring::rand::SystemRandom::new()).unwrap();
    let pair = Ed25519KeyPair::from_pkcs8(pkcs8.as_ref()).unwrap();
    Key {
        private: EncodingKey::from_ed_der(pkcs8.as_ref()),
        public: BASE64_URL_SAFE_NO_PAD.encode(pair.public_key()),
    }
}

async fn web_app(key: &Key) -> MockServer {
    let public = json!({ "kid": "k1", "alg": "EdDSA", "kty": "OKP", "crv": "Ed25519", "x": key.public });
    let server = MockServer::start().await;
    let keys = ResponseTemplate::new(200).set_body_json(json!({ "keys": [public] }));
    Mock::given(path("/api/auth/jwks")).respond_with(keys).mount(&server).await;
    server
}

fn checker(web: &MockServer) -> TokenChecker {
    TokenChecker::new(web.uri(), format!("{}/api/auth/jwks", web.uri()))
}

fn claims(web: &MockServer) -> Value {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs();
    json!({
        "iss": web.uri(), "aud": "rox-gateway", "exp": now + 600,
        "sub": USER_ID, "guest": false,
    })
}

fn sign(claims: &Value, key: &Key, key_id: &str) -> String {
    let header = Header { kid: Some(key_id.into()), ..Header::new(Algorithm::EdDSA) };
    encode(&header, claims, &key.private).unwrap()
}

#[tokio::test]
async fn a_good_token_says_who_you_are() {
    let key = new_key();
    let web = web_app(&key).await;
    let user = checker(&web).check(&sign(&claims(&web), &key, "k1")).await.unwrap();
    assert_eq!(user, User { id: USER_ID, guest: false });
}

#[tokio::test]
async fn bad_claims_are_refused() {
    let key = new_key();
    let web = web_app(&key).await;
    let checker = checker(&web);
    for (claim, bad_value) in [
        ("exp", json!(1_000_000)),
        ("aud", json!("another-service")),
        ("iss", json!("https://evil.example")),
        ("guest", json!(null)),
    ] {
        let mut claims = claims(&web);
        claims[claim] = bad_value;
        assert!(checker.check(&sign(&claims, &key, "k1")).await.is_err(), "accepted a bad {claim}");
    }
}

#[tokio::test]
async fn forged_tokens_are_refused() {
    let key = new_key();
    let web = web_app(&key).await;
    let checker = checker(&web);
    let attacker = new_key();
    assert!(checker.check(&sign(&claims(&web), &attacker, "k1")).await.is_err(), "wrong key");
    assert!(checker.check(&sign(&claims(&web), &attacker, "k2")).await.is_err(), "unknown key id");
    assert!(checker.check("not.a.token").await.is_err());
}

#[tokio::test]
async fn unknown_key_ids_do_not_flood_the_web_app() {
    let key = new_key();
    let web = web_app(&key).await;
    let checker = checker(&web);
    for i in 0..20 {
        checker.check(&sign(&claims(&web), &key, &format!("made-up-{i}"))).await.unwrap_err();
    }
    assert_eq!(web.received_requests().await.unwrap().len(), 1);
}
