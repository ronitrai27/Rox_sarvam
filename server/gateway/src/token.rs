//! Checks the short-lived token Better Auth signs, using Better Auth's public keys. It can never create one.

use std::time::{Duration, Instant};

use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode, decode_header, jwk::JwkSet};
use tokio::sync::Mutex;

use crate::{error::Error, user::User};

const AUDIENCE: &str = "rox-gateway";
const REFETCH_AFTER: Duration = Duration::from_secs(30);

pub struct TokenChecker {
    issuer: String,
    keys_url: String,
    keys: Mutex<Option<CachedKeys>>,
}

struct CachedKeys {
    set: JwkSet,
    fetched: Instant,
}

impl TokenChecker {
    pub fn new(issuer: String, keys_url: String) -> Self {
        Self { issuer, keys_url, keys: Mutex::new(None) }
    }

    pub async fn check(&self, token: &str) -> Result<User, Error> {
        let key_id = decode_header(token)?.kid.ok_or(Error::Unauthorized)?;
        let key = self.public_key(&key_id).await?;

        let mut rules = Validation::new(Algorithm::EdDSA);
        rules.set_audience(&[AUDIENCE]);
        rules.set_issuer(&[&self.issuer]);
        rules.set_required_spec_claims(&["exp", "aud", "iss", "sub"]);

        Ok(decode::<User>(token, &key, &rules)?.claims)
    }

    async fn public_key(&self, key_id: &str) -> Result<DecodingKey, Error> {
        let mut keys = self.keys.lock().await;

        let refetch = match keys.as_ref() {
            None => true,
            Some(cached) => cached.set.find(key_id).is_none() && cached.fetched.elapsed() > REFETCH_AFTER,
        };
        if refetch {
            let set = reqwest::get(&self.keys_url).await?.error_for_status()?.json().await?;
            *keys = Some(CachedKeys { set, fetched: Instant::now() });
        }

        let key = keys.as_ref().and_then(|cached| cached.set.find(key_id)).ok_or(Error::Unauthorized)?;
        Ok(DecodingKey::from_jwk(key)?)
    }
}
