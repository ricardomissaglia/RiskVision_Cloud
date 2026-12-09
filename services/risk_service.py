import pandas as pd
from services.database import connect


def list_projects():
    with connect() as con:
        rows = con.execute(
            "SELECT id, name, COALESCE(number, '') AS number, COALESCE(last_update, '') AS last_update, created_at FROM projects ORDER BY name"
        ).fetchall()
    return [dict(r) for r in rows]


def list_categories():
    with connect() as con:
        rows = con.execute("SELECT id, name FROM categories ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def get_project_metrics(project_id: int) -> dict:
    with connect() as con:
        total = con.execute("SELECT COUNT(*) FROM risk_register WHERE project_id=?", (project_id,)).fetchone()[0]
        assessed = con.execute(
            "SELECT COUNT(*) FROM risk_register WHERE project_id=? AND assessment_status='Avaliado'",
            (project_id,),
        ).fetchone()[0]
        high = con.execute(
            "SELECT COUNT(*) FROM risk_register WHERE project_id=? AND rating='Alto'",
            (project_id,),
        ).fetchone()[0]
        counts = con.execute(
            "SELECT rating, COUNT(*) AS qty FROM risk_register WHERE project_id=? GROUP BY rating",
            (project_id,),
        ).fetchall()
        top_risks = con.execute(
            """SELECT rc.code AS Código, rc.name AS Risco, rr.rating AS Nível,
                      COALESCE(rr.exposure, 0) AS Score
               FROM risk_register rr
               JOIN risk_catalog rc ON rc.id = rr.risk_id
               WHERE rr.project_id=?
               ORDER BY CASE rr.rating WHEN 'Alto' THEN 1 WHEN 'Médio' THEN 2 WHEN 'Baixo' THEN 3 ELSE 4 END,
                        rr.exposure DESC LIMIT 12""",
            (project_id,),
        ).fetchall()

    return {
        "total": total,
        "assessed": assessed,
        "pending": total - assessed,
        "high": high,
        "distribution": [dict(r) for r in counts],
        "top_risks": pd.DataFrame([dict(r) for r in top_risks]),
    }


def get_consolidated_metrics() -> dict:
    with connect() as con:
        projects = con.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        total = con.execute("SELECT COUNT(*) FROM risk_register").fetchone()[0]
        pending = con.execute(
            "SELECT COUNT(*) FROM risk_register WHERE assessment_status!='Avaliado' OR assessment_status IS NULL"
        ).fetchone()[0]
        high = con.execute("SELECT COUNT(*) FROM risk_register WHERE rating='Alto'").fetchone()[0]
        late = con.execute(
            """SELECT COUNT(*) FROM action_plans
               WHERE COALESCE(status,'Pendente') NOT IN ('Concluído','Concluída','Cancelado')
                 AND due_date IS NOT NULL AND TRIM(due_date)<>'' AND date(due_date)<date('now')"""
        ).fetchone()[0]
        by_project = con.execute(
            """SELECT p.id, p.name AS Projeto, COUNT(rr.id) AS Mapeados,
                      SUM(CASE WHEN rr.assessment_status='Avaliado' THEN 1 ELSE 0 END) AS Avaliados,
                      SUM(CASE WHEN rr.assessment_status!='Avaliado' OR rr.assessment_status IS NULL THEN 1 ELSE 0 END) AS Pendentes,
                      SUM(CASE WHEN rr.rating='Alto' THEN 1 ELSE 0 END) AS Alto,
                      SUM(CASE WHEN rr.rating='Médio' THEN 1 ELSE 0 END) AS Médio,
                      SUM(CASE WHEN rr.rating='Baixo' THEN 1 ELSE 0 END) AS Baixo
               FROM projects p
               LEFT JOIN risk_register rr ON rr.project_id=p.id
               GROUP BY p.id, p.name ORDER BY p.name"""
        ).fetchall()
        by_category = con.execute(
            """SELECT c.name AS Categoria, COUNT(rr.id) AS Total
               FROM categories c
               JOIN risk_catalog rc ON rc.category_id=c.id
               JOIN risk_register rr ON rr.risk_id=rc.id
               GROUP BY c.id, c.name ORDER BY Total DESC, c.name LIMIT 8"""
        ).fetchall()
        plans_status = con.execute(
            "SELECT COALESCE(status,'Pendente') AS Status, COUNT(*) AS Quantidade FROM action_plans GROUP BY status"
        ).fetchall()

    return {
        "projects": projects,
        "risks": total,
        "pending": pending,
        "high": high,
        "late": late,
        "by_project": pd.DataFrame([dict(r) for r in by_project]),
        "by_category": pd.DataFrame([dict(r) for r in by_category]),
        "plans_status": pd.DataFrame([dict(r) for r in plans_status]),
    }


def get_register(project_id: int, category_id=None, level="Todas", search=""):
    sql = """
        SELECT rr.id, rc.code AS Código, c.name AS Categoria, rc.name AS Risco,
               rr.probability AS Probabilidade, rr.impact AS Perda,
               rr.exposure AS Exposição, rr.rating AS Classificação,
               rr.assessment_status AS Situação, COALESCE(rr.notes, '') AS Notas,
               rc.low_criterion, rc.medium_criterion, rc.high_criterion, rc.mitigation
        FROM risk_register rr
        JOIN risk_catalog rc ON rc.id = rr.risk_id
        JOIN categories c ON c.id = rc.category_id
        WHERE rr.project_id = ?
    """
    args = [project_id]
    if category_id is not None:
        sql += " AND c.id = ?"
        args.append(category_id)
    if level != "Todas":
        if level == "Pendente":
            sql += " AND rr.assessment_status = 'Pendente avaliação'"
        else:
            sql += " AND rr.rating = ?"
            args.append(level)
    if search.strip():
        q = f"%{search.strip()}%"
        sql += " AND (rc.code LIKE ? OR rc.name LIKE ? OR c.name LIKE ?)"
        args.extend([q, q, q])
    sql += " ORDER BY CAST(rc.code AS REAL)"

    with connect() as con:
        rows = con.execute(sql, args).fetchall()
    return [dict(r) for r in rows]

def get_catalog(search=""):
    q = f"%{search.strip()}%"
    with connect() as con:
        rows = con.execute(
            """SELECT rc.id, rc.code AS Código, c.name AS Categoria, rc.name AS Risco,
                      rc.low_criterion, rc.medium_criterion, rc.high_criterion, rc.mitigation
               FROM risk_catalog rc
               JOIN categories c ON c.id = rc.category_id
               WHERE rc.code LIKE ? OR rc.name LIKE ? OR c.name LIKE ?
               ORDER BY CAST(rc.code AS REAL)""",
            (q, q, q),
        ).fetchall()
    return [dict(r) for r in rows]


def get_category_report(project_id: int):
    with connect() as con:
        rows = con.execute(
            """SELECT c.name AS Categoria, COUNT(rr.id) AS Mapeados,
                      SUM(CASE WHEN rr.assessment_status='Avaliado' THEN 1 ELSE 0 END) AS Avaliados,
                      SUM(CASE WHEN rr.assessment_status!='Avaliado' THEN 1 ELSE 0 END) AS Pendentes,
                      SUM(CASE WHEN rr.rating='Baixo' THEN 1 ELSE 0 END) AS Baixo,
                      SUM(CASE WHEN rr.rating='Médio' THEN 1 ELSE 0 END) AS Médio,
                      SUM(CASE WHEN rr.rating='Alto' THEN 1 ELSE 0 END) AS Alto
               FROM categories c
               JOIN risk_catalog rc ON rc.category_id=c.id
               JOIN risk_register rr ON rr.risk_id=rc.id
               WHERE rr.project_id=?
               GROUP BY c.id, c.name ORDER BY c.id""",
            (project_id,),
        ).fetchall()
    return pd.DataFrame([dict(r) for r in rows])


def save_assessment(register_id: int, probability, impact, rating_choice: str, notes: str):
    p = int(probability) if probability else None
    i = int(impact) if impact else None
    exposure = p * i if (p and i) else None
    status = "Avaliado" if (p and i) else "Pendente avaliação"
    rating = rating_choice if rating_choice else ("Sem classificação" if status == "Avaliado" else "Pendente")

    with connect() as con:
        con.execute(
            """UPDATE risk_register
               SET probability=?, impact=?, exposure=?, rating=?, assessment_status=?, notes=?
               WHERE id=?""",
            (p, i, exposure, rating, status, notes.strip(), register_id),
        )


def clear_assessment(register_id: int):
    with connect() as con:
        con.execute(
            """UPDATE risk_register
               SET probability=NULL, impact=NULL, exposure=NULL, rating='Pendente',
                   assessment_status='Pendente avaliação', notes=NULL
               WHERE id=?""",
            (register_id,),
        )
        con.execute("DELETE FROM action_plans WHERE register_id=?", (register_id,))


def get_plans(project_id: int):
    with connect() as con:
        rows = con.execute(
            """SELECT ap.id, ap.register_id, rc.code AS Código, rc.name AS Risco,
                      COALESCE(ap.strategy, '') AS Estratégia,
                      COALESCE(ap.description, '') AS Descrição,
                      COALESCE(ap.responsible, '') AS Responsável,
                      COALESCE(ap.due_date, '') AS Prazo,
                      COALESCE(ap.status, 'Pendente') AS Status,
                      COALESCE(ap.history, '') AS Histórico
               FROM action_plans ap
               JOIN risk_register rr ON rr.id = ap.register_id
               JOIN risk_catalog rc ON rc.id = rr.risk_id
               WHERE rr.project_id=?
               ORDER BY CAST(rc.code AS REAL)""",
            (project_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def save_plan(register_id: int, strategy: str, description: str, responsible: str, due_date: str, status: str, history: str, plan_id=None):
    with connect() as con:
        if plan_id:
            con.execute(
                """UPDATE action_plans
                   SET register_id=?, strategy=?, description=?, responsible=?, due_date=?, status=?, history=?
                   WHERE id=?""",
                (register_id, strategy.strip(), description.strip(), responsible.strip(), due_date.strip(), status, history.strip(), plan_id),
            )
        else:
            con.execute(
                """INSERT OR REPLACE INTO action_plans
                   (register_id, strategy, description, responsible, due_date, status, history)
                   VALUES(?,?,?,?,?,?,?)""",
                (register_id, strategy.strip(), description.strip(), responsible.strip(), due_date.strip(), status, history.strip()),
            )


def delete_plan(plan_id: int):
    with connect() as con:
        con.execute("DELETE FROM action_plans WHERE id=?", (plan_id,))


def create_project(name: str, number: str, last_update: str):
    with connect() as con:
        cur = con.execute(
            "INSERT INTO projects(name, number, last_update) VALUES(?,?,?)",
            (name.strip(), number.strip(), last_update.strip()),
        )
        new_id = cur.lastrowid
        risks = con.execute("SELECT id FROM risk_catalog ORDER BY id").fetchall()
        con.executemany(
            "INSERT INTO risk_register(project_id, risk_id) VALUES(?,?)",
            [(new_id, r["id"]) for r in risks],
        )


def update_project(project_id: int, name: str, number: str, last_update: str):
    with connect() as con:
        con.execute(
            "UPDATE projects SET name=?, number=?, last_update=? WHERE id=?",
            (name.strip(), number.strip(), last_update.strip(), project_id),
        )


def delete_project(project_id: int) -> tuple[bool, str]:
    with connect() as con:
        count = con.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        if count <= 1:
            return False, "O sistema precisa manter pelo menos um projeto cadastrado."
        reg_ids = [r[0] for r in con.execute("SELECT id FROM risk_register WHERE project_id=?", (project_id,)).fetchall()]
        if reg_ids:
            con.executemany("DELETE FROM action_plans WHERE register_id=?", [(x,) for x in reg_ids])
        con.execute("DELETE FROM risk_register WHERE project_id=?", (project_id,))
        con.execute("DELETE FROM projects WHERE id=?", (project_id,))
    return True, "Projeto excluído com sucesso!"


def duplicate_risks(source_project_id: int, target_project_id: int, register_ids: list[int]) -> dict:
    copied = updated = skipped = plans_copied = 0
    with connect() as con:
        for item in register_ids:
            source = con.execute(
                "SELECT * FROM risk_register WHERE id=? AND project_id=?",
                (int(item), source_project_id),
            ).fetchone()
            if not source:
                continue
            target_row = con.execute(
                "SELECT * FROM risk_register WHERE project_id=? AND risk_id=?",
                (target_project_id, source["risk_id"]),
            ).fetchone()
            if target_row:
                if (
                    target_row["assessment_status"] == "Avaliado"
                    or target_row["probability"] is not None
                    or target_row["impact"] is not None
                ):
                    skipped += 1
                    continue
                con.execute(
                    """UPDATE risk_register
                       SET probability=?, impact=?, exposure=?, rating=?, assessment_status=?, notes=?
                       WHERE id=?""",
                    (
                        source["probability"],
                        source["impact"],
                        source["exposure"],
                        source["rating"],
                        source["assessment_status"],
                        source["notes"],
                        target_row["id"],
                    ),
                )
                target_id = target_row["id"]
                updated += 1
            else:
                cur = con.execute(
                    """INSERT INTO risk_register
                       (project_id, risk_id, probability, impact, exposure, rating, assessment_status, notes)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (
                        target_project_id,
                        source["risk_id"],
                        source["probability"],
                        source["impact"],
                        source["exposure"],
                        source["rating"],
                        source["assessment_status"],
                        source["notes"],
                    ),
                )
                target_id = cur.lastrowid
                copied += 1

            plan = con.execute("SELECT * FROM action_plans WHERE register_id=?", (source["id"],)).fetchone()
            if plan and not con.execute("SELECT 1 FROM action_plans WHERE register_id=?", (target_id,)).fetchone():
                con.execute(
                    """INSERT INTO action_plans
                       (register_id, strategy, description, responsible, due_date, status, history)
                       VALUES(?,?,?,?,?,?,?)""",
                    (
                        target_id,
                        plan["strategy"],
                        plan["description"],
                        plan["responsible"],
                        plan["due_date"],
                        plan["status"],
                        plan["history"],
                    ),
                )
                plans_copied += 1

    return {"copied": copied, "updated": updated, "skipped": skipped, "plans": plans_copied}


def export_register_csv(project_id: int) -> str:
    with connect() as con:
        rows = con.execute(
            """SELECT p.name AS Projeto, rc.code AS Código, c.name AS Categoria, rc.name AS Risco,
                      rr.probability AS Probabilidade, rr.impact AS Potencial_Perda,
                      rr.exposure AS Exposição, rr.rating AS Classificação,
                      rr.assessment_status AS Situação, COALESCE(rr.notes,'') AS Observações,
                      COALESCE(ap.strategy,'') AS Estratégia, COALESCE(ap.description,'') AS Ação,
                      COALESCE(ap.responsible,'') AS Responsável, COALESCE(ap.status,'') AS Status_Ação
               FROM risk_register rr
               JOIN risk_catalog rc ON rc.id=rr.risk_id
               JOIN categories c ON c.id=rc.category_id
               JOIN projects p ON p.id=rr.project_id
               LEFT JOIN action_plans ap ON ap.register_id=rr.id
               WHERE rr.project_id=?
               ORDER BY CAST(rc.code AS REAL)""",
            (project_id,),
        ).fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    return df.to_csv(index=False, sep=";").encode("utf-8-sig")

