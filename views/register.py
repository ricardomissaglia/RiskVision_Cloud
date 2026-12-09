import streamlit as st
import pandas as pd
from services.database import is_admin
from services.risk_service import (
    list_categories,
    list_projects,
    get_register,
    save_assessment,
    clear_assessment,
    duplicate_risks,
    export_register_csv,
)

def render_register_view(project_id: int, project_name: str):
    st.subheader(f"📋 Registro de Riscos — {project_name}")
    st.caption("Consulte, filtre, avalie e replique os riscos mapeados para este projeto.")

    categories = list_categories()
    cat_map = {"Todas": None}
    cat_map.update({f"{c['id']:02d} • {c['name']}": c["id"] for c in categories})

    col_f1, col_f2, col_f3, col_f4 = st.columns([2, 1.5, 1.2, 1])
    with col_f1:
        search = st.text_input("🔍 Pesquisar por código, risco ou categoria", placeholder="Ex: 1.01, Sponsor, Cronograma...")
    with col_f2:
        selected_cat = st.selectbox("Categoria", list(cat_map.keys()))
    with col_f3:
        selected_level = st.selectbox("Classificação", ["Todas", "Alto", "Médio", "Baixo", "Sem classificação", "Pendente"])
    with col_f4:
        st.write("")
        st.write("")
        csv_bytes = export_register_csv(project_id)
        st.download_button(
            "📥 Exportar CSV",
            data=csv_bytes,
            file_name=f"riscos_{project_name.lower().replace(' ', '_')}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    rows = get_register(
        project_id=project_id,
        category_id=cat_map[selected_cat],
        level=selected_level,
        search=search,
    )

    if not rows:
        st.warning("Nenhum risco encontrado com os filtros aplicados.")
        return

    df_display = pd.DataFrame(rows)[
        ["Código", "Categoria", "Risco", "Probabilidade", "Perda", "Exposição", "Classificação", "Situação"]
    ]
    st.dataframe(df_display, use_container_width=True, hide_index=True, height=340)

    st.markdown("---")
    if not is_admin():
        st.info("🔒 Modo Visitante: faça login como Administrador na barra lateral para avaliar ou duplicar riscos.")
        return


    tab_eval, tab_dup = st.tabs(["✏️ Avaliar / Editar Risco", "📑 Duplicar Riscos para Outro Projeto"])

    with tab_eval:
        risk_options = {f"{r['Código']} • {r['Risco']}": r for r in rows}
        selected_label = st.selectbox("Selecione o risco para avaliar:", list(risk_options.keys()))
        item = risk_options[selected_label]

        with st.expander("📖 Ver critérios de referência e mitigação sugerida", expanded=True):
            c_low, c_med, c_high = st.columns(3)
            with c_low:
                st.info(f"**BAIXO**\n\n{item['low_criterion'] or '—'}")
            with c_med:
                st.warning(f"**MÉDIO**\n\n{item['medium_criterion'] or '—'}")
            with c_high:
                st.error(f"**ALTO**\n\n{item['high_criterion'] or '—'}")
            if item["mitigation"]:
                st.caption(f"**Sugestões de Mitigação:**\n{item['mitigation']}")

        with st.form("form_avaliar_risco"):
            col_p, col_i, col_r = st.columns(3)
            prob_opts = ["", "1", "2", "3"]
            curr_p = str(int(item["Probabilidade"])) if pd.notna(item["Probabilidade"]) and item["Probabilidade"] else ""
            curr_i = str(int(item["Perda"])) if pd.notna(item["Perda"]) and item["Perda"] else ""
            curr_r = item["Classificação"] if item["Classificação"] in ("Baixo", "Médio", "Alto") else ""

            with col_p:
                prob = st.selectbox("Probabilidade (1 a 3)", prob_opts, index=prob_opts.index(curr_p))
            with col_i:
                impact = st.selectbox("Potencial de Perda (1 a 3)", prob_opts, index=prob_opts.index(curr_i))
            with col_r:
                rating = st.selectbox("Classificação", ["", "Baixo", "Médio", "Alto"], index=["", "Baixo", "Médio", "Alto"].index(curr_r))

            notes = st.text_area("Notas / Comentários", value=item["Notas"], height=90)

            b1, b2 = st.columns([1, 1])
            with b1:
                submitted = st.form_submit_button("💾 Salvar Avaliação", type="primary", use_container_width=True)
            with b2:
                cleared = st.form_submit_button("🧹 Limpar Avaliação", use_container_width=True)

            if submitted:
                save_assessment(item["id"], prob, impact, rating, notes)
                st.success(f"Avaliação do risco {item['Código']} salva com sucesso!")
                st.rerun()
            if cleared:
                clear_assessment(item["id"])
                st.info(f"Avaliação do risco {item['Código']} limpa.")
                st.rerun()

    with tab_dup:
        other_projects = [p for p in list_projects() if p["id"] != project_id]
        if not other_projects:
            st.info("Cadastre outro projeto na aba 'Projetos' antes de duplicar riscos.")
        else:
            proj_map = {f"{p['name']} ({p['number'] or 'sem número'})": p["id"] for p in other_projects}
            target_proj = st.selectbox("Projeto de destino:", list(proj_map.keys()))
            multi_options = {f"{r['Código']} • {r['Risco']}": r["id"] for r in rows}
            selected_multi = st.multiselect("Selecione um ou mais riscos para replicar:", list(multi_options.keys()))

            if st.button("📑 Duplicar Riscos Selecionados", type="primary"):
                if not selected_multi:
                    st.warning("Selecione pelo menos um risco para duplicar.")
                else:
                    ids = [multi_options[label] for label in selected_multi]
                    res = duplicate_risks(project_id, proj_map[target_proj], ids)
                    st.success(
                        f"Duplicação concluída! Novos: {res['copied']} | "
                        f"Pendentes preenchidos: {res['updated']} | "
                        f"Já avaliados ignorados: {res['skipped']} | "
                        f"Planos copiados: {res['plans']}"
                    )
