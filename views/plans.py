import streamlit as st
import pandas as pd
from services.database import is_admin
from services.risk_service import get_register, get_plans, save_plan, delete_plan

STATUS_OPTIONS = ["Pendente", "Em andamento", "Concluído", "Atrasado", "Cancelado"]

def render_plans_view(project_id: int, project_name: str):
    st.subheader(f"✅ Planos de Ação — {project_name}")
    st.caption("Gerencie estratégias de resposta, responsáveis, prazos e histórico de tratamento.")

    plans = get_plans(project_id)
    if not plans:
        st.info("Nenhum plano de ação cadastrado para este projeto ainda.")
    else:
        df_plans = pd.DataFrame(plans)[
            ["Código", "Risco", "Estratégia", "Descrição", "Responsável", "Prazo", "Status"]
        ]
        st.dataframe(df_plans, use_container_width=True, hide_index=True, height=300)

    st.markdown("---")
    if not is_admin():
        st.info("🔒 Modo Visitante: faça login como Administrador na barra lateral para criar, editar ou excluir planos de ação.")
        return

    tab_new, tab_edit = st.tabs(["➕ Novo / Atualizar Plano", "🗑️ Excluir Plano"])

    risks = get_register(project_id)
    risk_map = {f"{r['Código']} • {r['Risco']}": r["id"] for r in risks}

    with tab_new:
        plan_choices = {"➕ Criar novo plano de ação": None}
        plan_choices.update({f"Editar: {p['Código']} • {p['Risco']}": p for p in plans})

        selected_choice = st.selectbox("Modo de edição:", list(plan_choices.keys()))
        current_plan = plan_choices[selected_choice]

        with st.form("form_plano_acao"):
            default_risk_label = next(
                (lbl for lbl, rid in risk_map.items() if current_plan and rid == current_plan["register_id"]),
                next(iter(risk_map.keys()), ""),
            )
            risk_label = st.selectbox(
                "Risco associado:",
                list(risk_map.keys()),
                index=list(risk_map.keys()).index(default_risk_label) if default_risk_label in risk_map else 0,
            )

            c1, c2, c3 = st.columns([2, 1, 1])
            with c1:
                strategy = st.text_input(
                    "Estratégia",
                    value=current_plan["Estratégia"] if current_plan else "Redução da probabilidade de ocorrência",
                )
            with c2:
                responsible = st.text_input(
                    "Responsável",
                    value=current_plan["Responsável"] if current_plan else "",
                )
            with c3:
                due_date = st.text_input(
                    "Prazo (AAAA-MM-DD)",
                    value=current_plan["Prazo"] if current_plan else "",
                    placeholder="2026-12-31",
                )

            curr_status = current_plan["Status"] if (current_plan and current_plan["Status"] in STATUS_OPTIONS) else "Pendente"
            status = st.selectbox("Status", STATUS_OPTIONS, index=STATUS_OPTIONS.index(curr_status))
            description = st.text_area(
                "Descrição da ação / observação",
                value=current_plan["Descrição"] if current_plan else "",
                height=90,
            )
            history = st.text_area(
                "Histórico de acompanhamento",
                value=current_plan["Histórico"] if current_plan else "",
                height=70,
            )

            if st.form_submit_button("💾 Salvar Plano de Ação", type="primary"):
                save_plan(
                    register_id=risk_map[risk_label],
                    strategy=strategy,
                    description=description,
                    responsible=responsible,
                    due_date=due_date,
                    status=status,
                    history=history,
                    plan_id=current_plan["id"] if current_plan else None,
                )
                st.success("Plano de ação salvo com sucesso!")
                st.rerun()

    with tab_edit:
        if not plans:
            st.caption("Não há planos cadastrados para excluir.")
        else:
            del_map = {f"{p['Código']} • {p['Risco']} ({p['Status']})": p["id"] for p in plans}
            del_choice = st.selectbox("Selecione o plano para excluir:", list(del_map.keys()))
            if st.button("🗑️ Confirmar Exclusão do Plano"):
                delete_plan(del_map[del_choice])
                st.success("Plano excluído.")
                st.rerun()
