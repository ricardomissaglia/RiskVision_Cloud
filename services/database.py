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
def _sync_cloud_sizing_project(con):
    for old_name in ("Call Center", "Migração de Site"):
        old_proj = con.execute("SELECT id FROM projects WHERE name=?", (old_name,)).fetchone()
        if old_proj:
            pid = old_proj["id"]
            con.execute("DELETE FROM action_plans WHERE register_id IN (SELECT id FROM risk_register WHERE project_id=?)", (pid,))
            con.execute("DELETE FROM risk_register WHERE project_id=?", (pid,))
            con.execute("DELETE FROM projects WHERE id=?", (pid,))

    novos_riscos = [
        (
            "7.07", 7,
            "Dimensionamento Insuficiente (Capacity Planning) e Gargalo de Concorrência",
            "Capacidade computacional dimensionada com folga e validada por testes de carga.",
            "Capacidade ajustada para carga média, mas sem validação para picos simultâneos.",
            "Proporção crítica de vCPU/RAM por usuário simultâneo, com alto risco de thrashing de memória e colapso sob concorrência.",
            "Revisar dimensionamento (112 vCPUs e 896 GB RAM para 1,5M usuários), implementar cache distribuído e testes de carga."
        ),
        (
            "7.08", 7,
            "Indisponibilidade Multi-AZ e Perda/Sequestro de Dados (Ransomware)",
            "Arquitetura Multi-AZ (HA 2x) com backups imutáveis (WORM) e geo-redundantes (GRS).",
            "Redundância parcial apenas na camada de aplicação e backups sem bloqueio de exclusão.",
            "Ambiente crítico 24x7 concentrado em zona única e backups mutáveis expostos a ransomware.",
            "Distribuir os 14 servidores e SGBD em Zonas de Disponibilidade distintas (SLA 99,99%) e habilitar backup WORM + GRS."
        )
    ]
    for code, cat_id, name, low, med, high, mit in novos_riscos:
        con.execute(
            "INSERT OR IGNORE INTO risk_catalog (code, category_id, name, low_criterion, medium_criterion, high_criterion, mitigation) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (code, cat_id, name, low, med, high, mit),
        )

    project_name = "Migração Cloud - Exemplo para IA (Cliente: IA)"
    exists = con.execute("SELECT id FROM projects WHERE name=?", (project_name,)).fetchone()
    if exists:
        return

    con.execute(
        "INSERT INTO projects(name, number, last_update) VALUES(?, '2.0', '2026-12-11')",
        (project_name,),
    )
    target_id = con.execute("SELECT id FROM projects WHERE name=?", (project_name,)).fetchone()["id"]

    diagnosticos_cloud = {
        "7.07": (3, 3, "Alto", "CRÍTICO (Parecer IA): 112 vCPUs e 896 GB RAM para 1.500.000 usuários simultâneos (0,00007 vCPU/usuário) colapsará sob concorrência real.", "Mitigar — Revisão de Arquitetura", "Revisar dimensionamento de 112 vCPUs / 896 GB RAM, implementar camada de cache e realizar teste de carga.", "Arquiteto Cloud / DBA", "Em andamento"),
        "4.03": (3, 3, "Alto", "FINOPS: Operação 24x7 (730h/mês) estimada em R$ 52.937,62/mês no Azure (R$ 2,42M em 36 meses) vs R$ 37.513,97/mês no GCP. Risco de estouro sem Reserved Instances e risco cambial (base R$ 5,7449).", "Mitigar — Otimização FinOps", "Contratar Azure Reserved Instances / Savings Plans de 1 a 3 anos (economia estimada de 40% a 50%) e avaliar trava cambial.", "FinOps / Compras", "Pendente"),
        "7.08": (2, 3, "Alto", "ARQUITETURA & SEGURANÇA: Produção crítica 24x7 exige Multi-AZ (HA 2x) nos 14 servidores + banco e backup de 1000 GB com imutabilidade WORM e GRS contra ransomware.", "Mitigar — Resiliência & Segurança", "Configurar deploy Multi-AZ nos 14 servidores e banco (SLA 99,99%) e habilitar cofre de backup WORM + GRS.", "Segurança da Informação / Infra", "Pendente"),
        "7.04": (2, 3, "Médio", "REDE & EGRESS: Tráfego de saída de 2.000 GB/mês (2 TB/mês) pode gerar custos elevados de banda larga na origem sem CDN (Azure Front Door).", "Mitigar — Cache de Borda (CDN)", "Implantar Azure Front Door / CDN para cache agressivo de assets e reduzir os 2 TB/mês de tráfego Egress.", "Engenharia DevOps", "Pendente"),
        "7.03": (2, 2, "Médio", "STORAGE & IOPS: Total de 6.000 GB (4000 GB Storage + 1TB Banco + 1TB Backup). Risco de provisionamento excedente de SSD Premium sem Lifecycle Management.", "Mitigar — Tiering de Storage", "Aplicar Lifecycle Management movendo backups antigos para Cool/Archive Blob Storage e restringir SSD Premium ao banco.", "Engenharia Cloud", "Pendente"),
        "1.03": (2, 2, "Médio", "GOVERNANÇA CLOUD: Necessidade de Azure Policy para bloquear SKUs superdimensionados, Tags obrigatórias de centro de custo e alertas de anomalia no Cost Management.", "Mitigar — Políticas Automatizadas", "Aplicar Azure Policy para restringir SKUs, exigir Tags obrigatórias e configurar alertas de anomalia no Cost Management.", "Governança de TI", "Pendente"),
        "8.02": (2, 3, "Médio", "MIGRAÇÃO DE DADOS: Migração de 1.000 GB de banco de dados (PostgreSQL / MySQL) e 4.000 GB de storage em ambiente de produção crítica 24x7.", "Mitigar — Plano de Cutover", "Executar ensaio de migração dos 1000 GB de PostgreSQL/MySQL com replicação contínua (CDC) para minimizar janela de parada.", "DBA / Líder de Migração", "Pendente"),
    }
    catalogo = con.execute("SELECT id, code FROM risk_catalog").fetchall()
    for r in catalogo:
        code = r["code"]
        risk_id = r["id"]
        if code in diagnosticos_cloud:
            prob, imp, rating, notes, strat, act_desc, resp, status = diagnosticos_cloud[code]
            con.execute(
                "INSERT INTO risk_register (project_id, risk_id, probability, impact, exposure, rating, assessment_status, notes) VALUES (?, ?, ?, ?, ?, ?, 'Avaliado', ?)",
                (target_id, risk_id, prob, imp, prob * imp, rating, notes),
            )
            reg_id = con.execute(
                "SELECT id FROM risk_register WHERE project_id=? AND risk_id=?",
                (target_id, risk_id),
            ).fetchone()["id"]
            con.execute(
                "INSERT INTO action_plans(register_id, strategy, description, responsible, status, history) VALUES (?, ?, ?, ?, ?, '[2026-12-11] Carga gerada via parecer Cloud Sizing & Cost Estimator.')",
                (reg_id, strat, act_desc, resp, status),
            )
        else:
            con.execute(
                "INSERT INTO risk_register (project_id, risk_id, probability, impact, exposure, rating, assessment_status, notes) VALUES (?, ?, 1, 1, 1, 'Baixo', 'Avaliado', '')",
                (target_id, risk_id),
            )

    con.execute(
        "INSERT INTO audit_log(table_name, record_id, operation, details) VALUES('projects', ?, 'CLOUD_SIZING_SEED', 'Projeto Migração Cloud criado a partir do Cloud Sizing & Cost Estimator')",
        (target_id,),
    )
@st.cache_resource
def _run_seed_once():
    with open(SEED_FILE, encoding="utf-8") as f:
        seed = json.load(f)
    with connect() as con:
        con.executescript(
            "CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, number TEXT, last_update TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);"
            "CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);"
            "CREATE TABLE IF NOT EXISTS risk_catalog(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, category_id INTEGER NOT NULL, name TEXT NOT NULL, low_criterion TEXT, medium_criterion TEXT, high_criterion TEXT, mitigation TEXT, FOREIGN KEY(category_id) REFERENCES categories(id));"
            "CREATE TABLE IF NOT EXISTS risk_register(id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL, risk_id INTEGER NOT NULL, probability INTEGER, impact INTEGER, exposure INTEGER, rating TEXT NOT NULL DEFAULT 'Pendente', assessment_status TEXT NOT NULL DEFAULT 'Pendente avaliação', notes TEXT, FOREIGN KEY(project_id) REFERENCES projects(id), FOREIGN KEY(risk_id) REFERENCES risk_catalog(id), UNIQUE(project_id, risk_id));"
            "CREATE TABLE IF NOT EXISTS action_plans(id INTEGER PRIMARY KEY AUTOINCREMENT, register_id INTEGER NOT NULL UNIQUE, strategy TEXT, description TEXT, responsible TEXT, due_date TEXT, status TEXT NOT NULL DEFAULT 'Pendente', history TEXT, FOREIGN KEY(register_id) REFERENCES risk_register(id) ON DELETE CASCADE);"
            "CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, table_name TEXT, record_id INTEGER, operation TEXT, details TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);"
        )
        if con.execute("SELECT COUNT(*) FROM risk_catalog").fetchone()[0] == 0:
            con.executemany(
                "INSERT INTO categories(id,name) VALUES(?,?)",
                [(c["id"], c["name"]) for c in seed["categories"]],
            )
            con.executemany(
                "INSERT INTO risk_catalog (code,category_id,name,low_criterion,medium_criterion,high_criterion,mitigation) VALUES(?,?,?,?,?,?,?)",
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
                    "INSERT INTO risk_register (project_id,risk_id,probability,impact,exposure,rating,assessment_status,notes) VALUES(?,?,?,?,?,?,?,?)",
                    (project_id, r["id"], prob, impact, exposure, rating, status, d.get("notes", "")),
                )
        if con.execute("SELECT COUNT(*) FROM action_plans").fetchone()[0] == 0:
            for p in seed.get("plans", []):
                reg = con.execute(
                    "SELECT rr.id FROM risk_register rr JOIN risk_catalog rc ON rc.id=rr.risk_id WHERE rc.code=?",
                    (p["code"],),
                ).fetchone()
                if reg:
                    con.execute(
                        "INSERT INTO action_plans(register_id,strategy,description,responsible,status,history) VALUES(?,?,?,?,?,?)",
                        (reg["id"], p["strategy"], p["description"], p["responsible"], p["status"], p["history"]),
                    )
        _sync_cloud_sizing_project(con)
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
