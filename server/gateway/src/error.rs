//! What can go wrong. The browser gets a short message; the details only go to our log.

use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};

#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("not logged in")]
    Unauthorized,
    #[error("bad token: {0}")]
    BadToken(#[from] jsonwebtoken::errors::Error),
    #[error("could not fetch the login keys: {0}")]
    LoginKeys(#[from] reqwest::Error),
    #[error("the voice server did not answer: {0}")]
    VoiceDown(reqwest::Error),
    #[error("every voice line is taken")]
    VoiceBusy,
    #[error("Composio did not answer: {0}")]
    AppsDown(reqwest::Error),
    #[error("the computer did not answer: {0}")]
    ComputerDown(reqwest::Error),
    #[error("this app cannot be connected")]
    UnknownApp,
    #[error("{0}")]
    BadWish(&'static str),
    #[error("{0}")]
    Refused(&'static str),
    #[error("{0}")]
    OverBudget(String),
    #[error("this job is over")]
    JobOver,
    #[error("this call is still running")]
    StillRunning,
    #[error("database: {0}")]
    Database(#[from] sqlx::Error),
}

impl IntoResponse for Error {
    fn into_response(self) -> Response {
        match self {
            Error::Unauthorized | Error::BadToken(_) => (StatusCode::UNAUTHORIZED, "not logged in").into_response(),
            Error::VoiceBusy => (StatusCode::TOO_MANY_REQUESTS, "too many calls").into_response(),
            Error::VoiceDown(_) => {
                tracing::error!(error = %self, "no voice");
                (StatusCode::BAD_GATEWAY, "voice is not available").into_response()
            }
            Error::UnknownApp => (StatusCode::NOT_FOUND, "this app cannot be connected").into_response(),
            Error::BadWish(why) => (StatusCode::BAD_REQUEST, why).into_response(),
            Error::Refused(why) => (StatusCode::CONFLICT, why).into_response(),
            Error::OverBudget(why) => (StatusCode::PAYMENT_REQUIRED, why).into_response(),
            Error::JobOver => (StatusCode::GONE, "this job is over").into_response(),
            Error::StillRunning => (StatusCode::SERVICE_UNAVAILABLE, "this call is still running").into_response(),
            Error::AppsDown(_) => {
                tracing::error!(error = %self, "no apps");
                (StatusCode::BAD_GATEWAY, "apps are not available").into_response()
            }
            Error::ComputerDown(_) => (StatusCode::BAD_GATEWAY, "the computer is not available").into_response(),
            Error::LoginKeys(_) | Error::Database(_) => {
                tracing::error!(error = %self, "request failed");
                (StatusCode::INTERNAL_SERVER_ERROR, "something went wrong").into_response()
            }
        }
    }
}
