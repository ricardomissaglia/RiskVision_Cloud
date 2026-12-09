import sqlite3
import json
from pathlib import Path
import streamlit as st
import libsql_client
import hmac


ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "gestor_riscos.db"
SEED_FILE = ROOT / "dados_iniciais.json"

class TursoRow(dict):
    def __init__(self, columns, values):
        super().__init__(zip(columns, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class TursoCursor:
    def __init__(self, columns, rows, lastrowid=None, rowcount=None):
        self._rows = [TursoRow(columns, r) for r in rows]
        self._pos = 0
        self.lastrowid = lastrowid
        self.rowcount = rowcount if rowcount is not None else len(self._rows)

    def fetchone(self):
        if self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self):
        rest = self._rows[self._pos:]
        self._pos = len(self._rows)
        return rest

def _is_read_query(sql: str) -> bool:
    prefix = sql.strip().upper()
    return prefix.startswith("SELECT") or prefix.startswith("WITH") or prefix.startswith("PRAGMA")


@st.cache_data(ttl=5, show_spinner=False)
def _cached_turso_select(sql: str, params_tuple: tuple):
    wrapper = _get_turso_wrapper()
    args = list(params_tuple)
    try:
        res = wrapper.client.execute(sql, args)
    except Exception:
        wrapper._reset_client()
        res = wrapper.client.execute(sql, args)
    return tuple(res.columns), tuple(tuple(r) for r in res.rows)


def clear_db_cache():
    _cached_turso_select.clear()


class TursoConnectionWrapper:
    def __init__(self, url: str, auth_token: str):
        self.http_url = url.replace("libsql://", "https://")
        self.auth_token = auth_token
        self.client = libsql_client.create_client_sync(url=self.http_url, auth_token=self.auth_token)

    def _reset_client(self):
        try:
            self.client.close()
        except Exception:
            pass
        self.client = libsql_client.create_client_sync(url=self.http_url, auth_token=self.auth_token)

    def execute(self, sql: str, params=()):
        params_tuple = tuple(params) if params else ()
        if _is_read_query(sql):
            cols, rows = _cached_turso_select(sql, params_tuple)
            return TursoCursor(cols, rows)

        args = list(params_tuple)
        try:
            res = self.client.execute(sql, args)
        except Exception:
            self._reset_client()
            res = self.client.execute(sql, args)

        clear_db_cache()
        return TursoCursor(
            res.columns,
            res.rows,
            lastrowid=getattr(res, "last_insert_rowid", None),
            rowcount=getattr(res, "rows_affected", None),
        )

    def executemany(self, sql: str, seq_of_params):
        lista = list(seq_of_params)
        if not lista:
            return
        stmts = [(sql, list(p) if p else []) for p in lista]
        try:
            self.client.batch(stmts)
        except Exception:
            self._reset_client()
            self.client.batch(stmts)
        clear_db_cache()

    def executescript(self, script: str):
        stmts = [s.strip() for s in script.split(";") if s.strip()]
        if not stmts:
            return
        try:
            self.client.batch(stmts)
        except Exception:
            self._reset_client()
            self.client.batch(stmts)
        clear_db_cache()

    def commit(self):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False


@st.cache_resource
def _get_turso_wrapper():
    return TursoConnectionWrapper(
        url=st.secrets["turso"]["url"],
        auth_token=st.secrets["turso"]["token"],
    )


def has_turso_secrets() -> bool:
    try:
        return "turso" in st.secrets
    except Exception:
        return False


def connect():
    if has_turso_secrets():
        return _get_turso_wrapper()
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def connect():
    if has_turso_secrets():
        return _get_turso_wrapper()
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _ensure_requested_projects(con):
    source = con.execute(
        "SELECT id FROM projects WHERE name='Migração ERP Microsiga' ORDER BY id LIMIT 1"
    ).fetchone()
    if not source:
        source = con.execute("SELECT id FROM projects ORDER BY id LIMIT 1").fetchone()
    if not source:
        return
    source_id = source["id"]

    for project_name in ("Call Center", "Migração de Site"):
        project_existed = con.execute(
            "SELECT 1 FROM projects WHERE name=? LIMIT 1", (project_name,)
        ).fetchone() is not None
        con.execute(
            "INSERT INTO projects(name, number) SELECT ?, NULL "
            "WHERE NOT EXISTS (SELECT 1 FROM projects WHERE name=?)",
            (project_name, project_name),
        )
        target = con.execute(
            "SELECT id FROM projects WHERE name=? ORDER BY id LIMIT 1",
            (project_name,),
        ).fetchone()
        target_id = target["id"]

        con.execute(
            """INSERT OR IGNORE INTO risk_register
               (project_id, risk_id, probability, impact, exposure, rating,
                assessment_status, notes)
               SELECT ?, risk_id, probability, impact, exposure, rating,
                      assessment_status, notes
               FROM risk_register WHERE project_id=?""",
            (target_id, source_id),
        )

        con.execute(
            """INSERT OR IGNORE INTO action_plans
               (register_id, strategy, description, responsible, due_date, status, history)
               SELECT target_rr.id, ap.strategy, ap.description, ap.responsible,
                      ap.due_date, ap.status, ap.history
               FROM action_plans ap
               JOIN risk_register source_rr ON source_rr.id=ap.register_id
               JOIN risk_register target_rr
                 ON target_rr.project_id=? AND target_rr.risk_id=source_rr.risk_id
               WHERE source_rr.project_id=?
                 AND NOT EXISTS (
                   SELECT 1 FROM action_plans existing
                   WHERE existing.register_id=target_rr.id
                 )""",
            (target_id, source_id),
        )

        if not project_existed:
            con.execute(
                """INSERT INTO audit_log(table_name, record_id, operation, details)
                   VALUES('projects', ?, 'MIGRATION_SEED',
                          'Projeto criado/preenchido com riscos de Migração ERP Microsiga')""",
                (target_id,),
            )

@st.cache_resource
def _run_seed_once():
    with open(SEED_FILE, encoding="utf-8") as f:
        seed = json.load(f)
    with connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS projects(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, number TEXT,
          last_update TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS categories(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
        CREATE TABLE IF NOT EXISTS risk_catalog(
          id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,
          category_id INTEGER NOT NULL, name TEXT NOT NULL,
          low_criterion TEXT, medium_criterion TEXT, high_criterion TEXT,
          mitigation TEXT, FOREIGN KEY(category_id) REFERENCES categories(id));
        CREATE TABLE IF NOT EXISTS risk_register(
          id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
          risk_id INTEGER NOT NULL, probability INTEGER, impact INTEGER,
          exposure INTEGER, rating TEXT NOT NULL DEFAULT 'Pendente',
          assessment_status TEXT NOT NULL DEFAULT 'Pendente avaliação',
          notes TEXT, FOREIGN KEY(project_id) REFERENCES projects(id),
          FOREIGN KEY(risk_id) REFERENCES risk_catalog(id),
          UNIQUE(project_id, risk_id));
        CREATE TABLE IF NOT EXISTS action_plans(
          id INTEGER PRIMARY KEY AUTOINCREMENT, register_id INTEGER NOT NULL UNIQUE,
          strategy TEXT, description TEXT, responsible TEXT, due_date TEXT,
          status TEXT NOT NULL DEFAULT 'Pendente', history TEXT,
          FOREIGN KEY(register_id) REFERENCES risk_register(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS audit_log(
          id INTEGER PRIMARY KEY AUTOINCREMENT, table_name TEXT, record_id INTEGER,
          operation TEXT, details TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        if con.execute("SELECT COUNT(*) FROM risk_catalog").fetchone()[0] == 0:
            con.executemany(
                "INSERT INTO categories(id,name) VALUES(?,?)",
                [(c["id"], c["name"]) for c in seed["categories"]],
            )
            con.executemany(
                """INSERT INTO risk_catalog
                   (code,category_id,name,low_criterion,medium_criterion,high_criterion,mitigation)
                   VALUES(?,?,?,?,?,?,?)""",
                [
                    (
                        r["code"],
                        r["category_id"],
                        r["name"] or "Risco adicional sem descrição",
                        r["low"],
                        r["medium"],
                        r["high"],
                        r["mitigation"],
                    )
                    for r in seed["risks"]
                ],
            )
        if con.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0:
            p = seed["project"]
            con.execute(
                "INSERT INTO projects(name,number,last_update) VALUES(?,?,?)",
                (p["name"], p["number"], p["last_update"]),
            )
        con.execute("UPDATE projects SET name='Migração ERP Microsiga' WHERE name='TCI - ERP Microsiga'")
        con.execute(
            "UPDATE projects SET name='Migração ERP Microsiga' WHERE name='Projeto de Exemplo' AND (SELECT COUNT(*) FROM projects)=1"
        )
        if con.execute("SELECT COUNT(*) FROM risk_register").fetchone()[0] == 0:
            project_id = con.execute("SELECT id FROM projects ORDER BY id LIMIT 1").fetchone()["id"]
            rows = con.execute("SELECT id,code FROM risk_catalog").fetchall()
            diag = seed["diagnoses"]
            for r in rows:
                d = diag.get(r["code"], {})
                prob, impact = d.get("probability"), d.get("impact")
                exposure = d.get("score")
                if exposure is None and prob and impact:
                    exposure = prob * impact
                evaluated = bool(prob and impact)
                rating = d.get("rating") or ("Sem classificação" if evaluated else "Pendente")
                status = "Avaliado" if evaluated else "Pendente avaliação"
                con.execute(
                    """INSERT INTO risk_register
                       (project_id,risk_id,probability,impact,exposure,rating,assessment_status,notes)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (project_id, r["id"], prob, impact, exposure, rating, status, d.get("notes", "")),
                )
        if con.execute("SELECT COUNT(*) FROM action_plans").fetchone()[0] == 0:
            for p in seed.get("plans", []):
                reg = con.execute(
                    """SELECT rr.id FROM risk_register rr
                       JOIN risk_catalog rc ON rc.id=rr.risk_id WHERE rc.code=?""",
                    (p["code"],),
                ).fetchone()
                if reg:
                    con.execute(
                        """INSERT INTO action_plans(register_id,strategy,description,responsible,status,history)
                           VALUES(?,?,?,?,?,?)""",
                        (reg["id"], p["strategy"], p["description"], p["responsible"], p["status"], p["history"]),
                    )
        _ensure_requested_projects(con)
    return True


def initialize():
    _run_seed_once()


def get_admin_password() -> str:
    try:
        return str(st.secrets["admin"]["password"])
    except Exception:
        return "admin123"

def check_admin_password(typed_password: str) -> bool:
    if not typed_password:
        return False
    return hmac.compare_digest(typed_password.strip(), get_admin_password())

def is_admin() -> bool:
    return bool(st.session_state.get("is_admin", False))

