//! Starts a voice call: a logged-in user asks, the voice server opens a room and returns the key to it.

use axum::Json;
use axum::extract::State;
use axum::http::StatusCode;
use serde::{Deserialize, Serialize};

use crate::{error::Error, routes::App, user::User};

#[derive(Serialize, Deserialize)]
pub struct Wish {
    language: String,
}

#[derive(Serialize, Deserialize)]
pub struct Room {
    url: String,
    token: String,
}

pub async fn start(State(app): State<App>, user: User, Json(wish): Json<Wish>) -> Result<Json<Room>, Error> {
    let answer = reqwest::Client::new()
        .post(format!("{}/call", app.voice_url))
        .json(&wish)
        .send()
        .await
        .map_err(Error::VoiceDown)?;

    if answer.status() == StatusCode::TOO_MANY_REQUESTS {
        return Err(Error::VoiceBusy);
    }
    let room = answer.error_for_status().map_err(Error::VoiceDown)?.json().await.map_err(Error::VoiceDown)?;
    tracing::info!(user = %user.id, "call started");
    Ok(Json(room))
}
