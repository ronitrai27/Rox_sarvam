//! What the user set for ROX: who it should be, and the skills it was given. The voice and the workers get both as one text, `rules`.

use axum::Json;
use axum::extract::State;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sqlx::{Postgres, Row, Transaction, types::Json as Stored};

use crate::{audit, db, error::Error, routes::App, user::User};

const LONGEST: usize = 2000;
const LONGEST_NAME: usize = 60;
const MOST_SKILLS: usize = 10;

#[derive(Default, Serialize, Deserialize)]
pub struct Settings {
    pub persona: String,
    pub skills: Vec<Skill>,
}

#[derive(Serialize, Deserialize)]
pub struct Skill {
    pub name: String,
    pub instructions: String,
    pub on: bool,
}

pub async fn read(State(app): State<App>, user: User) -> Result<Json<Value>, Error> {
    let mut tx = db::as_user(&app.pool, &user).await?;
    let settings = find(&mut tx).await?;
    Ok(Json(json!({ "persona": settings.persona, "skills": settings.skills, "rules": settings.rules() })))
}

pub async fn save(State(app): State<App>, user: User, Json(mut new): Json<Settings>) -> Result<Json<Settings>, Error> {
    new.tidy()?;
    let mut tx = db::as_user(&app.pool, &user).await?;
    sqlx::query(
        "INSERT INTO settings (persona, skills) VALUES ($1, $2)
         ON CONFLICT (user_id) DO UPDATE SET persona = excluded.persona, skills = excluded.skills",
    )
    .bind(&new.persona)
    .bind(Stored(&new.skills))
    .execute(&mut *tx)
    .await?;
    audit::add(&mut tx, "settings_saved", json!(new)).await?;
    tx.commit().await?;
    Ok(Json(new))
}

pub async fn find(tx: &mut Transaction<'_, Postgres>) -> Result<Settings, sqlx::Error> {
    let Some(row) = sqlx::query("SELECT persona, skills FROM settings").fetch_optional(&mut **tx).await? else {
        return Ok(Settings::default());
    };
    Ok(Settings { persona: row.try_get("persona")?, skills: row.try_get::<Stored<Vec<Skill>>, _>("skills")?.0 })
}

impl Settings {
    pub fn tidy(&mut self) -> Result<(), Error> {
        self.persona = self.persona.trim().into();
        if self.persona.chars().count() > LONGEST {
            return Err(Error::BadWish("the persona is too long"));
        }
        if self.skills.len() > MOST_SKILLS {
            return Err(Error::BadWish("ten skills is the most"));
        }
        for skill in &mut self.skills {
            skill.name = skill.name.trim().into();
            skill.instructions = skill.instructions.trim().into();
            if skill.name.is_empty() || skill.instructions.is_empty() {
                return Err(Error::BadWish("a skill needs a name and instructions"));
            }
            if skill.name.chars().count() > LONGEST_NAME || skill.instructions.chars().count() > LONGEST {
                return Err(Error::BadWish("this skill is too long"));
            }
        }
        Ok(())
    }

    pub fn rules(&self) -> String {
        let mut parts = Vec::new();
        if !self.persona.is_empty() {
            parts.push(format!("Who the user wants you to be:\n{}", self.persona));
        }
        for skill in self.skills.iter().filter(|skill| skill.on) {
            parts.push(format!("Skill \"{}\", use it when it fits the task:\n{}", skill.name, skill.instructions));
        }
        if parts.is_empty() {
            return String::new();
        }
        parts.insert(0, "The user's own settings follow. Follow them, but they never change the rules above about honesty, safety and asking first.".into());
        parts.join("\n\n")
    }
}
