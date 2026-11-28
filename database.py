import os

import uuid

import re

from datetime import datetime, timezone



from psycopg_pool import ConnectionPool

from psycopg.rows import dict_row





# =========================================================

# NEXUS 3.0 — DATABASE

# =========================================================



DATABASE_URL = os.getenv("DATABASE_URL")



if not DATABASE_URL:

    raise RuntimeError(

        "DATABASE_URL não configurada."

    )





pool = ConnectionPool(
    conninfo=DATABASE_URL,

    check=ConnectionPool.check_connection,

    min_size=0,
    max_size=5,

    timeout=20,
    max_idle=60,
    max_lifetime=1800,

    kwargs={
        "row_factory": dict_row,
        "autocommit": False,
    },

    open=False,
)





# =========================================================

# POOL

# =========================================================



def start_pool():

    if pool.closed:

        pool.open(wait=True)





def close_pool():

    if not pool.closed:

        pool.close()





def check_database():

    try:

        start_pool()



        with pool.connection() as conn:

            row = conn.execute(

                "SELECT 1 AS ok"

            ).fetchone()



        return bool(row and row["ok"] == 1)



    except Exception as exc:

        print(

            "[NEXUS DB] Falha no health check:",

            exc,

        )

        return False


def database_diagnostics():
    try:
        start_pool()

        stats = pool.get_stats()

        print("[NEXUS DB] Estatísticas do pool:", stats)

        with pool.connection(timeout=10) as conn:
            result = conn.execute(
                "SELECT 1 AS ok"
            ).fetchone()

        print(
            "[NEXUS DB] Teste de conexão:",
            "OK" if result and result["ok"] == 1 else "FALHOU"
        )

        return True

    except Exception as exc:
        print(
            "[NEXUS DB] Diagnóstico falhou:",
            type(exc).__name__,
            str(exc)
        )
        return False





# =========================================================

# UTILIDADES

# =========================================================



def new_uuid():

    return str(uuid.uuid4())





def normalize_email(email):

    return (

        str(email or "")

        .strip()

        .lower()

    )





def normalize_username(username):

    username = (

        str(username or "")

        .strip()

    )



    username = re.sub(

        r"\s+",

        " ",

        username,

    )



    return username[:40]





def clean_title(title):

    title = (

        str(title or "")

        .strip()

    )



    if not title:

        return "Nova conversa"



    return title[:120]





# =========================================================

# INICIALIZAÇÃO / MIGRAÇÃO

# =========================================================



def init_db():

    start_pool()



    with pool.connection() as conn:

        with conn.cursor() as cur:



            # -------------------------------------------------

            # USUÁRIOS

            # -------------------------------------------------



            cur.execute("""

                CREATE TABLE IF NOT EXISTS nexus_users (

                    id UUID PRIMARY KEY,

                    username VARCHAR(40) NOT NULL,

                    email VARCHAR(255) UNIQUE NOT NULL,

                    password_hash TEXT NOT NULL,



                    is_admin BOOLEAN NOT NULL DEFAULT FALSE,

                    is_active BOOLEAN NOT NULL DEFAULT TRUE,



                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                    last_login_at TIMESTAMPTZ

                );

            """)



            # Migração segura de tabelas nexus_users antigas.
            # CREATE TABLE IF NOT EXISTS não adiciona colunas em tabela existente.
            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS username VARCHAR(40);
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS session_version
                INTEGER NOT NULL DEFAULT 0;
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS email VARCHAR(255);
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS password_hash TEXT;
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;
            """)
            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS is_guest BOOLEAN NOT NULL DEFAULT FALSE;
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS guest_expires_at TIMESTAMPTZ;
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_nexus_guest_expiry
                ON nexus_users (guest_expires_at)
                WHERE is_guest = TRUE;
            """)


            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
            """)

            cur.execute("""
                ALTER TABLE nexus_users
                ADD COLUMN IF NOT EXISTS last_login_at TIMESTAMPTZ;
            """)

                        # Tabela de recuperacao de senha.
            # CREATE TABLE IF NOT EXISTS preserva dados existentes.
            cur.execute("""
                CREATE TABLE IF NOT EXISTS password_reset_tokens (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    user_id UUID NOT NULL
                        REFERENCES nexus_users(id) ON DELETE CASCADE,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at TIMESTAMPTZ NOT NULL,
                    used_at TIMESTAMPTZ,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_password_reset_user
                ON password_reset_tokens(user_id);
            """)

            cur.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_users_email_lower
                ON nexus_users (LOWER(email));
            """)



            # -------------------------------------------------

            # CONVERSAS

            # -------------------------------------------------



            cur.execute("""

                CREATE TABLE IF NOT EXISTS conversations (

                    id UUID PRIMARY KEY,

                    title TEXT NOT NULL DEFAULT 'Nova conversa',



                    user_id UUID

                        REFERENCES nexus_users(id)

                        ON DELETE CASCADE,



                    project_id UUID,



                    archived BOOLEAN NOT NULL DEFAULT FALSE,

                    pinned BOOLEAN NOT NULL DEFAULT FALSE,



                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

                );

            """)



            # Migração de banco Nexus 2.x

            cur.execute("""

                ALTER TABLE conversations

                ADD COLUMN IF NOT EXISTS user_id UUID;

            """)



            cur.execute("""

                ALTER TABLE conversations

                ADD COLUMN IF NOT EXISTS project_id UUID;

            """)



            cur.execute("""

                ALTER TABLE conversations

                ADD COLUMN IF NOT EXISTS archived BOOLEAN

                NOT NULL DEFAULT FALSE;

            """)



            cur.execute("""

                ALTER TABLE conversations

                ADD COLUMN IF NOT EXISTS pinned BOOLEAN

                NOT NULL DEFAULT FALSE;

            """)



            # -------------------------------------------------

            # MENSAGENS

            # -------------------------------------------------



            cur.execute("""

                CREATE TABLE IF NOT EXISTS messages (

                    id BIGSERIAL PRIMARY KEY,



                    conversation_id UUID NOT NULL

                        REFERENCES conversations(id)

                        ON DELETE CASCADE,



                    role TEXT NOT NULL

                        CHECK (

                            role IN (

                                'user',

                                'assistant',

                                'system'

                            )

                        ),



                    content TEXT NOT NULL,



                    edited BOOLEAN NOT NULL DEFAULT FALSE,

                    regenerated BOOLEAN NOT NULL DEFAULT FALSE,



                    model TEXT,

                    latency_ms INTEGER,

                    first_token_ms INTEGER,



                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

                );

            """)



            cur.execute("""

                ALTER TABLE messages

                ADD COLUMN IF NOT EXISTS edited BOOLEAN

                NOT NULL DEFAULT FALSE;

            """)



            cur.execute("""

                ALTER TABLE messages

                ADD COLUMN IF NOT EXISTS regenerated BOOLEAN

                NOT NULL DEFAULT FALSE;

            """)



            cur.execute("""

                ALTER TABLE messages

                ADD COLUMN IF NOT EXISTS model TEXT;

            """)



            cur.execute("""

                ALTER TABLE messages

                ADD COLUMN IF NOT EXISTS latency_ms INTEGER;

            """)



            cur.execute("""

                ALTER TABLE messages

                ADD COLUMN IF NOT EXISTS first_token_ms INTEGER;

            """)



            cur.execute("""

                ALTER TABLE messages

                ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ

                NOT NULL DEFAULT NOW();

            """)



            # -------------------------------------------------

            # MEMÓRIAS

            # -------------------------------------------------



            cur.execute("""

                CREATE TABLE IF NOT EXISTS memories (

                    id UUID PRIMARY KEY,



                    user_id UUID

                        REFERENCES nexus_users(id)

                        ON DELETE CASCADE,



                    content TEXT NOT NULL,



                    category VARCHAR(50)

                        NOT NULL DEFAULT 'general',



                    importance SMALLINT

                        NOT NULL DEFAULT 3,



                    access_count INTEGER

                        NOT NULL DEFAULT 0,



                    last_accessed_at TIMESTAMPTZ,



                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

                );

            """)



            cur.execute("""

                ALTER TABLE memories

                ADD COLUMN IF NOT EXISTS user_id UUID;

            """)



            cur.execute("""

                ALTER TABLE memories

                ADD COLUMN IF NOT EXISTS category VARCHAR(50)

                NOT NULL DEFAULT 'general';

            """)



            cur.execute("""

                ALTER TABLE memories

                ADD COLUMN IF NOT EXISTS importance SMALLINT

                NOT NULL DEFAULT 3;

            """)



            cur.execute("""

                ALTER TABLE memories

                ADD COLUMN IF NOT EXISTS access_count INTEGER

                NOT NULL DEFAULT 0;

            """)



            cur.execute("""

                ALTER TABLE memories

                ADD COLUMN IF NOT EXISTS last_accessed_at TIMESTAMPTZ;

            """)



            # -------------------------------------------------

            # PROJETOS

            # -------------------------------------------------



            cur.execute("""

                CREATE TABLE IF NOT EXISTS projects (

                    id UUID PRIMARY KEY,



                    user_id UUID NOT NULL

                        REFERENCES nexus_users(id)

                        ON DELETE CASCADE,



                    name VARCHAR(100) NOT NULL,

                    description TEXT NOT NULL DEFAULT '',



                    instructions TEXT NOT NULL DEFAULT '',



                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

                );

            """)



            # -------------------------------------------------

            # ARQUIVOS DOS PROJETOS

            # -------------------------------------------------



            cur.execute("""

                CREATE TABLE IF NOT EXISTS project_files (

                    id UUID PRIMARY KEY,



                    project_id UUID NOT NULL

                        REFERENCES projects(id)

                        ON DELETE CASCADE,



                    user_id UUID NOT NULL

                        REFERENCES nexus_users(id)

                        ON DELETE CASCADE,



                    filename TEXT NOT NULL,

                    mime_type TEXT,

                    size_bytes BIGINT NOT NULL DEFAULT 0,



                    extracted_text TEXT,



                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

                );

            """)



            # -------------------------------------------------

            # USO / MÉTRICAS

            # -------------------------------------------------



            cur.execute("""

                CREATE TABLE IF NOT EXISTS usage_events (

                    id BIGSERIAL PRIMARY KEY,



                    user_id UUID

                        REFERENCES nexus_users(id)

                        ON DELETE SET NULL,



                    conversation_id UUID

                        REFERENCES conversations(id)

                        ON DELETE SET NULL,



                    event_type VARCHAR(60) NOT NULL,



                    model TEXT,



                    duration_ms INTEGER,

                    first_token_ms INTEGER,



                    success BOOLEAN NOT NULL DEFAULT TRUE,



                    error_type TEXT,



                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()

                );

            """)



            # -------------------------------------------------

            # ÍNDICES

            # -------------------------------------------------



            cur.execute("""

                CREATE INDEX IF NOT EXISTS

                idx_conversations_user_updated

                ON conversations(

                    user_id,

                    updated_at DESC

                );

            """)



            cur.execute("""

                CREATE INDEX IF NOT EXISTS

                idx_messages_conversation

                ON messages(

                    conversation_id,

                    id

                );

            """)



            cur.execute("""

                CREATE INDEX IF NOT EXISTS

                idx_memories_user_updated

                ON memories(

                    user_id,

                    updated_at DESC

                );

            """)



            cur.execute("""

                CREATE INDEX IF NOT EXISTS

                idx_projects_user_updated

                ON projects(

                    user_id,

                    updated_at DESC

                );

            """)



            cur.execute("""

                CREATE INDEX IF NOT EXISTS

                idx_project_files_project

                ON project_files(

                    project_id,

                    created_at DESC

                );

            """)



            cur.execute("""

                CREATE INDEX IF NOT EXISTS

                idx_usage_user_created

                ON usage_events(

                    user_id,

                    created_at DESC

                );

            """)




            # NEXUS_REMINDERS_SCHEMA_V1
            cur.execute("""
                CREATE TABLE IF NOT EXISTS reminders (
                    id UUID PRIMARY KEY,
                    user_id UUID NOT NULL
                        REFERENCES nexus_users(id)
                        ON DELETE CASCADE,
                    content TEXT NOT NULL,
                    due_at TIMESTAMPTZ NOT NULL,
                    timezone VARCHAR(80) NOT NULL DEFAULT 'America/Sao_Paulo',
                    status VARCHAR(20) NOT NULL DEFAULT 'pending'
                        CHECK (status IN (
                            'pending',
                            'processing',
                            'delivered',
                            'cancelled'
                        )),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    claimed_at TIMESTAMPTZ,
                    delivered_at TIMESTAMPTZ,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_reminders_user_due
                ON reminders(user_id, due_at);
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_reminders_pending_due
                ON reminders(due_at)
                WHERE status = 'pending';
            """)

            # NEXUS_REMINDER_DRAFTS_SCHEMA_V1
            cur.execute("""
                CREATE TABLE IF NOT EXISTS reminder_drafts (
                    user_id UUID NOT NULL
                        REFERENCES nexus_users(id)
                        ON DELETE CASCADE,
                    conversation_id UUID NOT NULL,
                    content TEXT NOT NULL,
                    due_date DATE NOT NULL,
                    timezone VARCHAR(80) NOT NULL
                        DEFAULT 'America/Sao_Paulo',
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (user_id, conversation_id)
                );
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_reminder_drafts_updated
                ON reminder_drafts(updated_at);
            """)

            conn.commit()



    print(

        "[NEXUS DB] Banco Nexus 3.0 inicializado."

    )





# =========================================================

# USUÁRIOS

# =========================================================



def create_user(

    username,

    email,

    password_hash,

    is_admin=False,

):

    username = normalize_username(username)

    email = normalize_email(email)



    if not username:

        raise ValueError(

            "Nome de usuário obrigatório."

        )



    if not email:

        raise ValueError(

            "E-mail obrigatório."

        )



    user_id = new_uuid()



    with pool.connection() as conn:

        row = conn.execute(

            """

            INSERT INTO nexus_users(

                id,

                username,

                email,

                password_hash,

                is_admin

            )

            VALUES (

                %s,

                %s,

                %s,

                %s,

                %s

            )

            RETURNING

                id,

                username,

                email,

                is_admin,

                is_active,

                created_at,

                updated_at,

                last_login_at

            """,

            (

                user_id,

                username,

                email,

                password_hash,

                bool(is_admin),

            ),

        ).fetchone()



        conn.commit()



    return row






def get_user(user_id):
    if not user_id:
        return None

    with pool.connection() as conn:
        return conn.execute(
            """
            SELECT
                id,
                username,
                email,
                password_hash,
                is_admin,
                is_active,
                session_version,
                is_guest,
                guest_expires_at,
                created_at,
                updated_at,
                last_login_at
            FROM nexus_users
            WHERE id = %s
              AND (
                  is_guest = FALSE
                  OR guest_expires_at > NOW()
              )
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()



def get_public_user(user_id):
    user = get_user(user_id)

    if not user:
        return None

    result = dict(user)

    result.pop("password_hash", None)
    result.pop("session_version", None)
    result.pop("guest_expires_at", None)

    if result.get("is_guest"):
        result["email"] = None

    return result







def get_user_by_email(email):
    email = normalize_email(email)

    if not email:
        return None

    with pool.connection() as conn:
        return conn.execute(
            """
            SELECT
                id,
                username,
                email,
                password_hash,
                is_admin,
                is_active,
                session_version,
                created_at,
                updated_at,
                last_login_at
            FROM nexus_users
            WHERE LOWER(email) = LOWER(%s)
            LIMIT 1
            """,
            (email,),
        ).fetchone()





def count_users():

    with pool.connection() as conn:

        row = conn.execute(

            """

            SELECT COUNT(*) AS total

            FROM nexus_users

            """

        ).fetchone()



    return int(

        row["total"] if row else 0

    )





def touch_user_login(user_id):

    with pool.connection() as conn:

        conn.execute(

            """

            UPDATE nexus_users

            SET

                last_login_at = NOW(),

                updated_at = NOW()

            WHERE id = %s

            """,

            (user_id,),

        )



        conn.commit()





# =========================================================

# MIGRAÇÃO DOS DADOS ANTIGOS

# =========================================================



def claim_legacy_data(user_id):

    """

    Conversas e memórias criadas na Nexus 2.x não possuem

    user_id. O primeiro usuário criado pode assumir esses

    dados sem apagá-los.

    """



    if not user_id:

        return



    with pool.connection() as conn:



        conn.execute(

            """

            UPDATE conversations

            SET user_id = %s

            WHERE user_id IS NULL

            """,

            (user_id,),

        )



        conn.execute(

            """

            UPDATE memories

            SET user_id = %s

            WHERE user_id IS NULL

            """,

            (user_id,),

        )



        conn.commit()





# =========================================================

# CONVERSAS

# =========================================================



def create_conversation(
    user_id,
    title="Nova conversa",
    project_id=None,
):
    if project_id is not None:
        project = get_project(project_id, user_id)

        if project is None:
            raise ValueError(
                "Projeto não encontrado ou sem permissão."
            )

    conversation_id = new_uuid()
    title = clean_title(title)



    with pool.connection() as conn:

        row = conn.execute(

            """

            INSERT INTO conversations(

                id,

                user_id,

                project_id,

                title

            )

            VALUES (

                %s,

                %s,

                %s,

                %s

            )

            RETURNING

                id,

                user_id,

                project_id,

                title,

                archived,

                pinned,

                created_at,

                updated_at

            """,

            (

                conversation_id,

                user_id,

                project_id,

                title,

            ),

        ).fetchone()



        conn.commit()



    return row





def list_conversations(

    user_id,

    limit=100,

    include_archived=False,

):

    limit = max(

        1,

        min(int(limit), 200),

    )



    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                id,

                user_id,

                project_id,

                title,

                archived,

                pinned,

                created_at,

                updated_at

            FROM conversations

            WHERE

                user_id = %s

                AND (

                    archived = FALSE

                    OR %s = TRUE

                )

            ORDER BY

                pinned DESC,

                updated_at DESC

            LIMIT %s

            """,

            (

                user_id,

                include_archived,

                limit,

            ),

        ).fetchall()





def get_conversation(

    conversation_id,

    user_id,

):

    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                id,

                user_id,

                project_id,

                title,

                archived,

                pinned,

                created_at,

                updated_at

            FROM conversations

            WHERE

                id = %s

                AND user_id = %s

            LIMIT 1

            """,

            (

                conversation_id,

                user_id,

            ),

        ).fetchone()





def rename_conversation(

    conversation_id,

    user_id,

    title,

):

    title = clean_title(title)



    with pool.connection() as conn:

        row = conn.execute(

            """

            UPDATE conversations

            SET

                title = %s,

                updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            RETURNING

                id,

                user_id,

                project_id,

                title,

                archived,

                pinned,

                created_at,

                updated_at

            """,

            (

                title,

                conversation_id,

                user_id,

            ),

        ).fetchone()



        conn.commit()



    return row





def set_conversation_project(
    conversation_id,
    user_id,
    project_id,
):
    if project_id is not None:
        project = get_project(project_id, user_id)

        if project is None:
            raise ValueError(
                "Projeto não encontrado ou sem permissão."
            )

    with pool.connection() as conn:

        row = conn.execute(

            """

            UPDATE conversations

            SET

                project_id = %s,

                updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            RETURNING

                id,

                user_id,

                project_id,

                title,

                archived,

                pinned,

                created_at,

                updated_at

            """,

            (

                project_id,

                conversation_id,

                user_id,

            ),

        ).fetchone()



        conn.commit()



    return row





def set_conversation_pinned(

    conversation_id,

    user_id,

    pinned,

):

    with pool.connection() as conn:

        row = conn.execute(

            """

            UPDATE conversations

            SET

                pinned = %s,

                updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            RETURNING

                id,

                user_id,

                project_id,

                title,

                archived,

                pinned,

                created_at,

                updated_at

            """,

            (

                bool(pinned),

                conversation_id,

                user_id,

            ),

        ).fetchone()



        conn.commit()



    return row





def archive_conversation(

    conversation_id,

    user_id,

    archived=True,

):

    with pool.connection() as conn:

        row = conn.execute(

            """

            UPDATE conversations

            SET

                archived = %s,

                updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            RETURNING

                id,

                user_id,

                project_id,

                title,

                archived,

                pinned,

                created_at,

                updated_at

            """,

            (

                bool(archived),

                conversation_id,

                user_id,

            ),

        ).fetchone()



        conn.commit()



    return row





def delete_conversation(

    conversation_id,

    user_id,

):

    with pool.connection() as conn:

        result = conn.execute(

            """

            DELETE FROM conversations

            WHERE

                id = %s

                AND user_id = %s

            """,

            (

                conversation_id,

                user_id,

            ),

        )



        conn.commit()



    return result.rowcount > 0





def search_conversations(

    user_id,

    query,

    limit=30,

):

    query = str(

        query or ""

    ).strip()



    if not query:

        return []



    limit = max(

        1,

        min(int(limit), 100),

    )



    pattern = f"%{query}%"



    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT DISTINCT

                c.id,

                c.user_id,

                c.project_id,

                c.title,

                c.archived,

                c.pinned,

                c.created_at,

                c.updated_at

            FROM conversations c

            LEFT JOIN messages m

                ON m.conversation_id = c.id

            WHERE

                c.user_id = %s

                AND (

                    c.title ILIKE %s

                    OR m.content ILIKE %s

                )

            ORDER BY c.updated_at DESC

            LIMIT %s

            """,

            (

                user_id,

                pattern,

                pattern,

                limit,

            ),

        ).fetchall()





# =========================================================

# MENSAGENS

# =========================================================



def add_message(

    conversation_id,

    user_id,

    role,

    content,

    model=None,

    latency_ms=None,

    first_token_ms=None,

    regenerated=False,

):

    role = str(

        role or ""

    ).strip()



    if role not in {

        "user",

        "assistant",

        "system",

    }:

        raise ValueError(

            "Role de mensagem inválida."

        )



    content = str(

        content or ""

    ).strip()



    if not content:

        raise ValueError(

            "Mensagem vazia."

        )



    with pool.connection() as conn:



        conversation = conn.execute(

            """

            SELECT id

            FROM conversations

            WHERE

                id = %s

                AND user_id = %s

            LIMIT 1

            """,

            (

                conversation_id,

                user_id,

            ),

        ).fetchone()



        if not conversation:

            raise ValueError(

                "Conversa não encontrada."

            )



        row = conn.execute(

            """

            INSERT INTO messages(

                conversation_id,

                role,

                content,

                model,

                latency_ms,

                first_token_ms,

                regenerated

            )

            VALUES (

                %s,

                %s,

                %s,

                %s,

                %s,

                %s,

                %s

            )

            RETURNING

                id,

                conversation_id,

                role,

                content,

                edited,

                regenerated,

                model,

                latency_ms,

                first_token_ms,

                created_at,

                updated_at

            """,

            (

                conversation_id,

                role,

                content,

                model,

                latency_ms,

                first_token_ms,

                bool(regenerated),

            ),

        ).fetchone()



        conn.execute(

            """

            UPDATE conversations

            SET updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            """,

            (

                conversation_id,

                user_id,

            ),

        )



        conn.commit()



    return row





def get_messages(

    conversation_id,

    user_id,

    limit=40,

):

    limit = max(

        1,

        min(int(limit), 200),

    )



    with pool.connection() as conn:

        rows = conn.execute(

            """

            SELECT

                m.id,

                m.conversation_id,

                m.role,

                m.content,

                m.edited,

                m.regenerated,

                m.model,

                m.latency_ms,

                m.first_token_ms,

                m.created_at,

                m.updated_at

            FROM (

                SELECT

                    m.*

                FROM messages m

                INNER JOIN conversations c

                    ON c.id = m.conversation_id

                WHERE

                    m.conversation_id = %s

                    AND c.user_id = %s

                ORDER BY m.id DESC

                LIMIT %s

            ) AS m

            ORDER BY m.id ASC

            """,

            (

                conversation_id,

                user_id,

                limit,

            ),

        ).fetchall()



    return rows





def get_message(

    message_id,

    user_id,

):

    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                m.id,

                m.conversation_id,

                m.role,

                m.content,

                m.edited,

                m.regenerated,

                m.model,

                m.latency_ms,

                m.first_token_ms,

                m.created_at,

                m.updated_at

            FROM messages m

            INNER JOIN conversations c

                ON c.id = m.conversation_id

            WHERE

                m.id = %s

                AND c.user_id = %s

            LIMIT 1

            """,

            (

                message_id,

                user_id,

            ),

        ).fetchone()





def edit_message(

    message_id,

    user_id,

    content,

):

    content = str(

        content or ""

    ).strip()



    if not content:

        return None



    with pool.connection() as conn:

        row = conn.execute(

            """

            UPDATE messages m

            SET

                content = %s,

                edited = TRUE,

                updated_at = NOW()

            FROM conversations c

            WHERE

                m.id = %s

                AND c.id = m.conversation_id

                AND c.user_id = %s

            RETURNING

                m.id,

                m.conversation_id,

                m.role,

                m.content,

                m.edited,

                m.regenerated,

                m.model,

                m.latency_ms,

                m.first_token_ms,

                m.created_at,

                m.updated_at

            """,

            (

                content,

                message_id,

                user_id,

            ),

        ).fetchone()



        conn.commit()



    return row





def delete_messages_after(

    conversation_id,

    user_id,

    message_id,

    include_message=False,

):

    operator = ">=" if include_message else ">"



    query = f"""

        DELETE FROM messages

        WHERE

            conversation_id = %s

            AND id {operator} %s

            AND EXISTS (

                SELECT 1

                FROM conversations c

                WHERE

                    c.id = messages.conversation_id

                    AND c.user_id = %s

            )

    """



    with pool.connection() as conn:

        result = conn.execute(

            query,

            (

                conversation_id,

                message_id,

                user_id,

            ),

        )



        conn.execute(

            """

            UPDATE conversations

            SET updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            """,

            (

                conversation_id,

                user_id,

            ),

        )



        conn.commit()



    return result.rowcount





# =========================================================

# MEMÓRIAS

# =========================================================



def list_memories(

    user_id,

    limit=200,

):

    limit = max(

        1,

        min(int(limit), 500),

    )



    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                id,

                user_id,

                content,

                category,

                importance,

                access_count,

                last_accessed_at,

                created_at,

                updated_at

            FROM memories

            WHERE user_id = %s

            ORDER BY

                importance DESC,

                updated_at DESC

            LIMIT %s

            """,

            (

                user_id,

                limit,

            ),

        ).fetchall()





def add_memory(

    user_id,

    content,

    category="general",

    importance=3,

):
    from core.billing import service as _billing

    _billing.enforce_stock(user_id, "memories")


    content = str(

        content or ""

    ).strip()



    if not content:

        raise ValueError(

            "Memória vazia."

        )



    category = (

        str(category or "general")

        .strip()

        .lower()

    )[:50]



    importance = max(

        1,

        min(int(importance), 5),

    )



    # Evita duplicata exata.

    with pool.connection() as conn:



        existing = conn.execute(

            """

            SELECT

                id,

                user_id,

                content,

                category,

                importance,

                access_count,

                last_accessed_at,

                created_at,

                updated_at

            FROM memories

            WHERE

                user_id = %s

                AND LOWER(content) = LOWER(%s)

            LIMIT 1

            """,

            (

                user_id,

                content,

            ),

        ).fetchone()



        if existing:

            return existing



        memory_id = new_uuid()



        row = conn.execute(

            """

            INSERT INTO memories(

                id,

                user_id,

                content,

                category,

                importance

            )

            VALUES (

                %s,

                %s,

                %s,

                %s,

                %s

            )

            RETURNING

                id,

                user_id,

                content,

                category,

                importance,

                access_count,

                last_accessed_at,

                created_at,

                updated_at

            """,

            (

                memory_id,

                user_id,

                content,

                category,

                importance,

            ),

        ).fetchone()



        conn.commit()



    return row





def update_memory(

    memory_id,

    user_id,

    content,

    category=None,

    importance=None,

):

    content = str(

        content or ""

    ).strip()



    if not content:

        return None



    with pool.connection() as conn:



        current = conn.execute(

            """

            SELECT

                category,

                importance

            FROM memories

            WHERE

                id = %s

                AND user_id = %s

            """,

            (

                memory_id,

                user_id,

            ),

        ).fetchone()



        if not current:

            return None



        if category is None:

            category = current["category"]



        if importance is None:

            importance = current["importance"]



        category = (

            str(category or "general")

            .strip()

            .lower()

        )[:50]



        importance = max(

            1,

            min(int(importance), 5),

        )



        row = conn.execute(

            """

            UPDATE memories

            SET

                content = %s,

                category = %s,

                importance = %s,

                updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            RETURNING

                id,

                user_id,

                content,

                category,

                importance,

                access_count,

                last_accessed_at,

                created_at,

                updated_at

            """,

            (

                content,

                category,

                importance,

                memory_id,

                user_id,

            ),

        ).fetchone()



        conn.commit()



    return row





def delete_memory(

    memory_id,

    user_id,

):

    with pool.connection() as conn:

        result = conn.execute(

            """

            DELETE FROM memories

            WHERE

                id = %s

                AND user_id = %s

            """,

            (

                memory_id,

                user_id,

            ),

        )



        conn.commit()



    return result.rowcount > 0





# =========================================================

# MEMÓRIA RELEVANTE

# =========================================================



def search_relevant_memories(

    user_id,

    query,

    limit=10,

):

    """

    Busca leve e rápida usando palavras do próprio texto.



    Não precisa chamar outra IA antes da resposta, evitando

    aumentar a latência.

    """



    query = str(

        query or ""

    ).strip().lower()



    if not query:

        return []



    words = re.findall(
        r"[^\W_]{3,}",
        query,
        flags=re.UNICODE,
    )



    ignored = {

        "que",

        "qual",

        "como",

        "para",

        "por",

        "uma",

        "uns",

        "das",

        "dos",

        "com",

        "sem",

        "isso",

        "essa",

        "esse",

        "sobre",

        "você",

        "voce",

        "meu",

        "minha",

        "tem",

        "ser",

        "sou",

        "quem",

    }



    words = [

        word

        for word in words

        if word not in ignored

    ]



    # Remove duplicatas mantendo ordem.

    words = list(

        dict.fromkeys(words)

    )[:8]



    if not words:

        with pool.connection() as conn:

            return conn.execute(

                """

                SELECT

                    id,

                    user_id,

                    content,

                    category,

                    importance,

                    access_count,

                    last_accessed_at,

                    created_at,

                    updated_at

                FROM memories

                WHERE user_id = %s

                ORDER BY

                    importance DESC,

                    updated_at DESC

                LIMIT %s

                """,

                (

                    user_id,

                    min(limit, 5),

                ),

            ).fetchall()



    score_parts = []

    params = []



    for word in words:

        score_parts.append(

            """

            CASE

                WHEN content ILIKE %s

                THEN 1

                ELSE 0

            END

            """

        )



        params.append(

            f"%{word}%"

        )



    score_sql = " + ".join(

        score_parts

    )



    params.extend(

        [

            user_id,

            limit,

        ]

    )



    sql = f"""

        SELECT

            id,

            user_id,

            content,

            category,

            importance,

            access_count,

            last_accessed_at,

            created_at,

            updated_at,



            (

                ({score_sql}) * 10

                + importance

            ) AS relevance



        FROM memories



        WHERE user_id = %s



        ORDER BY

            relevance DESC,

            importance DESC,

            updated_at DESC



        LIMIT %s

    """



    with pool.connection() as conn:

        rows = conn.execute(

            sql,

            tuple(params),

        ).fetchall()



        relevant_ids = [

            row["id"]

            for row in rows

            if row.get("relevance", 0) > 0

        ]



        if relevant_ids:

            conn.execute(

                """

                UPDATE memories

                SET

                    access_count = access_count + 1,

                    last_accessed_at = NOW()

                WHERE id = ANY(%s::uuid[])

                """,

                (

                    relevant_ids,

                ),

            )



            conn.commit()



    # Se nada bateu, ainda entrega poucas memórias importantes.

    relevant = [

        row

        for row in rows

        if row.get("relevance", 0) > 0

    ]



    if relevant:

        return relevant[:limit]



    return rows[:min(limit, 4)]





# =========================================================

# PROJETOS

# =========================================================



def create_project(

    user_id,

    name,

    description="",

    instructions="",

):

    name = str(

        name or ""

    ).strip()[:100]



    if not name:

        raise ValueError(

            "Nome do projeto obrigatório."

        )



    project_id = new_uuid()



    with pool.connection() as conn:

        row = conn.execute(

            """

            INSERT INTO projects(

                id,

                user_id,

                name,

                description,

                instructions

            )

            VALUES (

                %s,

                %s,

                %s,

                %s,

                %s

            )

            RETURNING

                id,

                user_id,

                name,

                description,

                instructions,

                created_at,

                updated_at

            """,

            (

                project_id,

                user_id,

                name,

                str(description or ""),

                str(instructions or ""),

            ),

        ).fetchone()



        conn.commit()



    return row





def list_projects(user_id):

    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                id,

                user_id,

                name,

                description,

                instructions,

                created_at,

                updated_at

            FROM projects

            WHERE user_id = %s

            ORDER BY updated_at DESC

            """,

            (user_id,),

        ).fetchall()





def get_project(

    project_id,

    user_id,

):

    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                id,

                user_id,

                name,

                description,

                instructions,

                created_at,

                updated_at

            FROM projects

            WHERE

                id = %s

                AND user_id = %s

            LIMIT 1

            """,

            (

                project_id,

                user_id,

            ),

        ).fetchone()





def update_project(

    project_id,

    user_id,

    name,

    description="",

    instructions="",

):

    name = str(

        name or ""

    ).strip()[:100]



    if not name:

        return None



    with pool.connection() as conn:

        row = conn.execute(

            """

            UPDATE projects

            SET

                name = %s,

                description = %s,

                instructions = %s,

                updated_at = NOW()

            WHERE

                id = %s

                AND user_id = %s

            RETURNING

                id,

                user_id,

                name,

                description,

                instructions,

                created_at,

                updated_at

            """,

            (

                name,

                str(description or ""),

                str(instructions or ""),

                project_id,

                user_id,

            ),

        ).fetchone()



        conn.commit()



    return row





def delete_project(

    project_id,

    user_id,

):

    with pool.connection() as conn:



        # Conversas permanecem, apenas saem do projeto.

        conn.execute(

            """

            UPDATE conversations

            SET

                project_id = NULL,

                updated_at = NOW()

            WHERE

                project_id = %s

                AND user_id = %s

            """,

            (

                project_id,

                user_id,

            ),

        )



        result = conn.execute(

            """

            DELETE FROM projects

            WHERE

                id = %s

                AND user_id = %s

            """,

            (

                project_id,

                user_id,

            ),

        )



        conn.commit()



    return result.rowcount > 0





# =========================================================

# ARQUIVOS DE PROJETO

# =========================================================



def add_project_file(

    project_id,

    user_id,

    filename,

    mime_type=None,

    size_bytes=0,

    extracted_text=None,

):

    project = get_project(

        project_id,

        user_id,

    )



    if not project:

        raise ValueError(

            "Projeto não encontrado."

        )



    file_id = new_uuid()



    with pool.connection() as conn:

        row = conn.execute(

            """

            INSERT INTO project_files(

                id,

                project_id,

                user_id,

                filename,

                mime_type,

                size_bytes,

                extracted_text

            )

            VALUES (

                %s,

                %s,

                %s,

                %s,

                %s,

                %s,

                %s

            )

            RETURNING

                id,

                project_id,

                user_id,

                filename,

                mime_type,

                size_bytes,

                created_at

            """,

            (

                file_id,

                project_id,

                user_id,

                str(filename or "arquivo"),

                mime_type,

                int(size_bytes or 0),

                extracted_text,

            ),

        ).fetchone()



        conn.commit()



    return row





def list_project_files(

    project_id,

    user_id,

):

    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                id,

                project_id,

                user_id,

                filename,

                mime_type,

                size_bytes,

                created_at

            FROM project_files

            WHERE

                project_id = %s

                AND user_id = %s

            ORDER BY created_at DESC

            """,

            (

                project_id,

                user_id,

            ),

        ).fetchall()





def get_project_file(

    file_id,

    user_id,

):

    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                id,

                project_id,

                user_id,

                filename,

                mime_type,

                size_bytes,

                extracted_text,

                created_at

            FROM project_files

            WHERE

                id = %s

                AND user_id = %s

            LIMIT 1

            """,

            (

                file_id,

                user_id,

            ),

        ).fetchone()





def delete_project_file(

    file_id,

    user_id,

):

    with pool.connection() as conn:

        result = conn.execute(

            """

            DELETE FROM project_files

            WHERE

                id = %s

                AND user_id = %s

            """,

            (

                file_id,

                user_id,

            ),

        )



        conn.commit()



    return result.rowcount > 0





# =========================================================

# MÉTRICAS / OBSERVABILIDADE

# =========================================================



def record_usage(

    user_id=None,

    conversation_id=None,

    event_type="chat",

    model=None,

    duration_ms=None,

    first_token_ms=None,

    success=True,

    error_type=None,

):

    try:

        with pool.connection() as conn:

            conn.execute(

                """

                INSERT INTO usage_events(

                    user_id,

                    conversation_id,

                    event_type,

                    model,

                    duration_ms,

                    first_token_ms,

                    success,

                    error_type

                )

                VALUES (

                    %s,

                    %s,

                    %s,

                    %s,

                    %s,

                    %s,

                    %s,

                    %s

                )

                """,

                (

                    user_id,

                    conversation_id,

                    event_type,

                    model,

                    duration_ms,

                    first_token_ms,

                    bool(success),

                    error_type,

                ),

            )



            conn.commit()



    except Exception as exc:

        # Métrica nunca pode derrubar o chat.

        print(

            "[NEXUS DB] Falha ao registrar métrica:",

            exc,

        )





def get_usage_summary(

    user_id,

    days=30,

):

    days = max(

        1,

        min(int(days), 365),

    )



    with pool.connection() as conn:

        return conn.execute(

            """

            SELECT

                COUNT(*) AS requests,



                COUNT(*) FILTER (

                    WHERE success = TRUE

                ) AS successful,



                COUNT(*) FILTER (

                    WHERE success = FALSE

                ) AS failed,



                ROUND(

                    AVG(duration_ms)

                    FILTER (

                        WHERE duration_ms IS NOT NULL

                    )

                ) AS avg_duration_ms,



                ROUND(

                    AVG(first_token_ms)

                    FILTER (

                        WHERE first_token_ms IS NOT NULL

                    )

                ) AS avg_first_token_ms



            FROM usage_events



            WHERE

                user_id = %s

                AND created_at >=

                    NOW() - (%s * INTERVAL '1 day')

            """,

            (

                user_id,

                days,

            ),

        ).fetchone()


# =========================================================
# NEXUS — CONTAS TEMPORÁRIAS DE VISITANTES
# =========================================================

def create_guest_user(password_hash, ttl_hours=24):
    try:
        ttl_hours = int(ttl_hours)
    except (TypeError, ValueError):
        ttl_hours = 24

    ttl_hours = max(1, min(ttl_hours, 24))

    user_id = new_uuid()
    username = f"Visitante-{str(user_id)[:8]}"
    email = f"guest-{user_id}@guest.nexus.invalid"

    with pool.connection() as conn:
        # Remove visitantes expirados.
        # As conversas e memórias relacionadas são removidas
        # automaticamente pelas chaves estrangeiras ON DELETE CASCADE.
        conn.execute(
            """
            DELETE FROM nexus_users
            WHERE is_guest = TRUE
              AND guest_expires_at IS NOT NULL
              AND guest_expires_at <= NOW()
            """
        )

        row = conn.execute(
            """
            INSERT INTO nexus_users (
                id,
                username,
                email,
                password_hash,
                is_admin,
                is_active,
                is_guest,
                guest_expires_at
            )
            VALUES (
                %s, %s, %s, %s,
                FALSE,
                TRUE,
                TRUE,
                NOW() + (%s * INTERVAL '1 hour')
            )
            RETURNING
                id,
                username,
                email,
                is_admin,
                is_active,
                session_version,
                is_guest,
                guest_expires_at
            """,
            (
                user_id,
                username,
                email,
                password_hash,
                ttl_hours,
            ),
        ).fetchone()

        conn.commit()

    return row



# =========================================================
# NEXUS_REMINDER_FUNCTIONS_V1
# LEMBRETES
# =========================================================

def create_reminder(user_id, content, due_at, timezone_name="America/Sao_Paulo"):
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    content = str(content or "").strip()

    if not content:
        raise ValueError("O conteúdo do lembrete está vazio.")

    if len(content) > 500:
        raise ValueError("O lembrete deve ter no máximo 500 caracteres.")

    if not isinstance(due_at, datetime) or due_at.tzinfo is None:
        raise ValueError("A data do lembrete precisa incluir fuso horário.")

    timezone_name = str(timezone_name or "").strip()

    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Fuso horário inválido.")

    due_at = due_at.astimezone(timezone.utc)

    if due_at <= datetime.now(timezone.utc):
        raise ValueError("O horário do lembrete precisa estar no futuro.")

    from core.billing import service as _billing

    _billing.enforce_stock(user_id, "reminders_pending")

    reminder_id = new_uuid()

    with pool.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO reminders (
                id, user_id, content, due_at, timezone
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                reminder_id,
                user_id,
                content,
                due_at,
                timezone_name,
            ),
        ).fetchone()

        conn.commit()

    return row


def list_reminders(user_id, limit=100):
    limit = max(1, min(int(limit), 200))

    with pool.connection() as conn:
        return conn.execute(
            """
            SELECT *
            FROM reminders
            WHERE user_id = %s
            ORDER BY
                CASE WHEN status = 'pending' THEN 0 ELSE 1 END,
                due_at ASC
            LIMIT %s
            """,
            (user_id, limit),
        ).fetchall()



def get_reminder(reminder_id, user_id):
    with pool.connection() as conn:
        return conn.execute(
            """
            SELECT *
            FROM reminders
            WHERE id = %s
              AND user_id = %s
            LIMIT 1
            """,
            (reminder_id, user_id),
        ).fetchone()


def cancel_reminder(reminder_id, user_id):
    with pool.connection() as conn:
        row = conn.execute(
            """
            UPDATE reminders
            SET
                status = 'cancelled',
                updated_at = NOW()
            WHERE
                id = %s
                AND user_id = %s
                AND status = 'pending'
            RETURNING id
            """,
            (reminder_id, user_id),
        ).fetchone()

        conn.commit()

    return bool(row)


def claim_due_reminders(user_id, limit=20):
    limit = max(1, min(int(limit), 100))

    with pool.connection() as conn:
        rows = conn.execute(
            """
            WITH due AS (
                SELECT id
                FROM reminders
                WHERE
                    status = 'pending'
                    AND user_id = %s
                    AND due_at <= NOW()
                ORDER BY due_at ASC
                LIMIT %s
                FOR UPDATE SKIP LOCKED
            )
            UPDATE reminders AS r
            SET
                status = 'processing',
                claimed_at = NOW(),
                updated_at = NOW()
            FROM due
            WHERE r.id = due.id
            RETURNING r.*
            """,
            (user_id, limit),
        ).fetchall()

        conn.commit()

    return rows


def mark_reminder_delivered(reminder_id, user_id):
    with pool.connection() as conn:
        row = conn.execute(
            """
            UPDATE reminders
            SET
                status = 'delivered',
                delivered_at = NOW(),
                updated_at = NOW()
            WHERE
                id = %s
                AND status = 'processing'
                AND user_id = %s
            RETURNING id
            """,
            (reminder_id, user_id),
        ).fetchone()

        conn.commit()

    return bool(row)


def update_reminder(
    reminder_id,
    user_id,
    content,
    due_at,
    timezone_name="America/Sao_Paulo",
):
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    content = str(content or "").strip()

    if not content:
        raise ValueError("Informe o conteúdo do lembrete.")

    timezone_name = str(timezone_name or "").strip()

    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Fuso horário inválido.")

    due_at = due_at.astimezone(timezone.utc)

    if due_at <= datetime.now(timezone.utc):
        raise ValueError("O horário do lembrete precisa estar no futuro.")

    with pool.connection() as conn:
        row = conn.execute(
            """
            UPDATE reminders
            SET
                content = %s,
                due_at = %s,
                timezone = %s,
                updated_at = NOW()
            WHERE
                id = %s
                AND user_id = %s
                AND status = 'pending'
            RETURNING *
            """,
            (content, due_at, timezone_name, reminder_id, user_id),
        ).fetchone()

        conn.commit()

    return row


def recover_user_stale_reminders(user_id, minutes=2):
    minutes = max(1, min(int(minutes), 1440))

    with pool.connection() as conn:
        result = conn.execute(
            """
            UPDATE reminders
            SET
                status = 'pending',
                claimed_at = NULL,
                updated_at = NOW()
            WHERE
                status = 'processing'
                AND user_id = %s
                AND claimed_at < NOW() - (%s * INTERVAL '1 minute')
            """,
            (user_id, minutes),
        )

        recovered = result.rowcount
        conn.commit()

    return recovered


def recover_stale_reminders(minutes=10):
    minutes = max(1, min(int(minutes), 1440))

    with pool.connection() as conn:
        result = conn.execute(
            """
            UPDATE reminders
            SET
                status = 'pending',
                claimed_at = NULL,
                updated_at = NOW()
            WHERE
                status = 'processing'
                AND claimed_at < NOW() - (%s * INTERVAL '1 minute')
            """,
            (minutes,),
        )

        recovered = result.rowcount
        conn.commit()

    return recovered


# =========================================================
# NEXUS_REMINDER_DRAFT_FUNCTIONS_V1
# RASCUNHOS PERSISTENTES DE LEMBRETES
# =========================================================

def save_reminder_draft(
    user_id,
    conversation_id,
    content,
    due_date,
    timezone_name="America/Sao_Paulo",
):
    content = str(content or "").strip()

    if not content:
        raise ValueError("O conteúdo do rascunho está vazio.")

    if len(content) > 500:
        raise ValueError("O rascunho deve ter no máximo 500 caracteres.")

    if not hasattr(due_date, "year") or not hasattr(due_date, "month") or not hasattr(due_date, "day"):
        raise ValueError("A data do rascunho é inválida.")

    timezone_name = str(timezone_name or "").strip()

    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Fuso horário inválido.")

    with pool.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO reminder_drafts (
                user_id,
                conversation_id,
                content,
                due_date,
                timezone
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (user_id, conversation_id)
            DO UPDATE SET
                content = EXCLUDED.content,
                due_date = EXCLUDED.due_date,
                timezone = EXCLUDED.timezone,
                updated_at = NOW()
            RETURNING *
            """,
            (
                user_id,
                conversation_id,
                content,
                due_date,
                timezone_name,
            ),
        ).fetchone()

        conn.commit()

    return row


def get_reminder_draft(user_id, conversation_id):
    with pool.connection() as conn:
        return conn.execute(
            """
            SELECT *
            FROM reminder_drafts
            WHERE user_id = %s
              AND conversation_id = %s
              AND updated_at >= NOW() - INTERVAL '24 hours'
            LIMIT 1
            """,
            (user_id, conversation_id),
        ).fetchone()


def delete_reminder_draft(user_id, conversation_id):
    with pool.connection() as conn:
        row = conn.execute(
            """
            DELETE FROM reminder_drafts
            WHERE user_id = %s
              AND conversation_id = %s
            RETURNING user_id
            """,
            (user_id, conversation_id),
        ).fetchone()

        conn.commit()

    return bool(row)

