from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app.py"
DB = ROOT / "database.py"

app_source = APP.read_text(encoding="utf-8-sig")
db_source = DB.read_text(encoding="utf-8-sig")

# Impede instalação duplicada.
if "def consume_shared_chat_limit(" in db_source:
    raise SystemExit("A proteção compartilhada já existe no database.py.")

if "database.consume_shared_chat_limit(" in app_source:
    raise SystemExit("A proteção compartilhada já existe no app.py.")

# Localiza a função init_db.
tree = ast.parse(db_source)
init = next(
    (n for n in tree.body
     if isinstance(n, ast.FunctionDef) and n.name == "init_db"),
    None
)

if init is None:
    raise SystemExit("ERRO: init_db não encontrada.")

lines = db_source.splitlines(keepends=True)
start = init.lineno - 1
end = init.end_lineno

commit_line = None

for i in range(start, end):
    if lines[i].strip() == "conn.commit()":
        commit_line = i

if commit_line is None:
    raise SystemExit("ERRO: conn.commit() não encontrado em init_db.")

table_sql = '''
            cur.execute("""
                CREATE TABLE IF NOT EXISTS chat_rate_limits (
                    user_id UUID PRIMARY KEY
                        REFERENCES nexus_users(id)
                        ON DELETE CASCADE,
                    attempts TIMESTAMPTZ[] NOT NULL
                        DEFAULT ARRAY[]::TIMESTAMPTZ[]
                );
            """)

'''

lines.insert(commit_line, table_sql)
db_source = "".join(lines)

db_source += '''

# =========================================================
# ANTISPAM COMPARTILHADO - NEXUS 3.0
# =========================================================

def consume_shared_chat_limit(user_id, limit=10, window=60):
    """
    Janela deslizante compartilhada entre processos.

    Retorna True quando a mensagem é permitida.
    Retorna False quando o limite foi atingido.

    A operação é atômica no PostgreSQL.
    """
    with pool.connection(timeout=10) as conn:
        row = conn.execute(
            """
            INSERT INTO chat_rate_limits (user_id, attempts)
            VALUES (%s, ARRAY[NOW()]::TIMESTAMPTZ[])
            ON CONFLICT (user_id)
            DO UPDATE SET attempts =
                CASE
                    WHEN cardinality(
                        ARRAY(
                            SELECT t
                            FROM unnest(chat_rate_limits.attempts) AS t
                            WHERE t > NOW() - (%s * INTERVAL '1 second')
                        )
                    ) >= %s
                    THEN chat_rate_limits.attempts
                    ELSE ARRAY(
                        SELECT t
                        FROM unnest(chat_rate_limits.attempts) AS t
                        WHERE t > NOW() - (%s * INTERVAL '1 second')
                    ) || NOW()
                END
            RETURNING attempts;
            """,
            (user_id, window, limit, window),
        ).fetchone()

        if not row:
            raise RuntimeError("Falha ao consultar limite de chat.")

        recent = [
            timestamp for timestamp in row["attempts"]
            if timestamp.timestamp() >
            __import__("time").time() - window
        ]

        # Atenção: esta versão inicial precisa distinguir
        # explicitamente mensagens aceitas de bloqueadas.
        return len(recent) <= limit
'''

# Não aplica automaticamente uma implementação cujo resultado
# não diferencia com segurança o 10º do 11º envio.
raise SystemExit(
    "Instalador interrompido com segurança: "
    "a operação SQL precisa retornar um indicador explícito "
    "de aceitação antes de alterar os arquivos."
)
