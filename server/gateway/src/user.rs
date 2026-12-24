//! Who is calling. A handler that asks for a `User` can only be reached with a valid token.

use axum::extract::FromRequestParts;
use axum::http::{header::AUTHORIZATION, request::Parts};
use serde::Deserialize;
use uuid::Uuid;

use crate::{error::Error, routes::App};

#[derive(Debug, PartialEq, Deserialize)]
pub struct User {
    #[serde(rename = "sub")]
    pub id: Uuid,
    pub guest: bool,
}

impl FromRequestParts<App> for User {
    type Rejection = Error;

    async fn from_request_parts(parts: &mut Parts, app: &App) -> Result<Self, Error> {
        let header = parts.headers.get(AUTHORIZATION).ok_or(Error::Unauthorized)?;
        let token = header.to_str().ok().and_then(|h| h.strip_prefix("Bearer ")).ok_or(Error::Unauthorized)?;
        app.tokens.check(token).await
    }
}
