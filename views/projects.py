import streamlit as st
import pandas as pd
from services.database import is_admin
from services.risk_service import list_projects, create_project, update_project, delete_project

def render_projects_view():
    st.subheader("🗂️ Cadastro e Gestão de Projetos")
    st.caption("Cada projeto mantém seu próprio registro independente de avaliações e planos de ação.")

    projects = list_projects()
    if projects:
        df_proj = pd.DataFrame(projects).rename(
            columns={
                "id": "ID",
                "name": "Nome do Projeto",
                "number": "Número / Código",
                "last_update": "Última Atualização",
                "created_at": "Criado em",
            }
        )
        st.dataframe(df_proj, use_container_width=True, hide_index=True)

    st.markdown("---")
    if not is_admin():
        st.info("🔒 Modo Visitante: faça login como Administrador na barra lateral para criar, alterar ou excluir projetos.")
        return
    tab_new, tab_edit, tab_del = st.tabs(["➕ Novo Projeto", "✏️ Editar Projeto", "🗑️ Excluir Projeto"])

    with tab_new:
        with st.form("form_novo_projeto"):
            c1, c2, c3 = st.columns([2, 1, 1])
            with c1:
                name = st.text_input("Nome do projeto *", placeholder="Ex: Implantação CRM Corporativo")
            with c2:
                number = st.text_input("Número / Código", placeholder="PRJ-2026-01")
            with c3:
                last_update = st.text_input("Data de referência", placeholder="2026-12-09")

            if st.form_submit_button("💾 Criar Projeto", type="primary"):
                if not name.strip():
                    st.warning("Informe o nome do projeto.")
                else:
                    create_project(name, number, last_update)
                    st.success(f"Projeto '{name.strip()}' criado com todo o catálogo de riscos!")
                    st.rerun()

    with tab_edit:
        proj_map = {f"{p['name']} ({p['number'] or 'sem número'})": p for p in projects}
        sel_label = st.selectbox("Selecione o projeto para editar:", list(proj_map.keys()))
        curr = proj_map[sel_label]

        with st.form("form_editar_projeto"):
            c1, c2, c3 = st.columns([2, 1, 1])
            with c1:
                e_name = st.text_input("Nome do projeto *", value=curr["name"])
            with c2:
                e_num = st.text_input("Número / Código", value=curr["number"])
            with c3:
                e_upd = st.text_input("Data de referência", value=curr["last_update"])

            if st.form_submit_button("💾 Salvar Alterações", type="primary"):
                if not e_name.strip():
                    st.warning("Informe o nome do projeto.")
                else:
                    update_project(curr["id"], e_name, e_num, e_upd)
                    st.success("Projeto atualizado!")
                    st.rerun()

    with tab_del:
        del_map = {f"{p['name']} ({p['number'] or 'sem número'})": p["id"] for p in projects}
        del_label = st.selectbox("Selecione o projeto para excluir:", list(del_map.keys()))
        st.warning("Atenção: excluir o projeto remove todas as avaliações e planos de ação associados a ele.")
        if st.button("🗑️ Confirmar Exclusão do Projeto"):
            ok, msg = delete_project(del_map[del_label])
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)
