//! Opens the database as one user, so Postgres hides everyone else's rows. Every query starts here.

use sqlx::{PgPool, Postgres, Transaction};

use crate::user::User;

pub async fn as_user(pool: &PgPool, user: &User) -> Result<Transaction<'static, Postgres>, sqlx::Error> {
    let mut tx = pool.begin().await?;
    sqlx::query("SELECT set_config('app.user_id', $1, true)")
        .bind(user.id.to_string())
        .execute(&mut *tx)
        .await?;
    Ok(tx)
}
