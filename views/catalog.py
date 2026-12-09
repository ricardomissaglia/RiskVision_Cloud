import streamlit as st
import pandas as pd
from services.risk_service import get_catalog, get_category_report, export_register_csv

def render_catalog_view():
    st.subheader("📚 Catálogo de Riscos & Critérios")
    st.caption("Biblioteca completa de categorias, riscos mapeados, critérios qualitativos e estratégias de mitigação.")

    search = st.text_input("🔍 Buscar no catálogo", placeholder="Digite código, palavra-chave ou categoria...")
    items = get_catalog(search)

    if not items:
        st.warning("Nenhum item encontrado no catálogo.")
        return

    df_cat = pd.DataFrame(items)[["Código", "Categoria", "Risco"]]
    st.dataframe(df_cat, use_container_width=True, hide_index=True, height=300)

    st.markdown("---")
    options = {f"{r['Código']} • {r['Risco']}": r for r in items}
    selected = st.selectbox("Inspecionar critérios detalhados:", list(options.keys()))
    detail = options[selected]

    c1, c2, c3 = st.columns(3)
    with c1:
        st.info(f"**🟢 Critério Baixo**\n\n{detail['low_criterion'] or 'Não definido'}")
    with c2:
        st.warning(f"**🟡 Critério Médio**\n\n{detail['medium_criterion'] or 'Não definido'}")
    with c3:
        st.error(f"**🔴 Critério Alto**\n\n{detail['high_criterion'] or 'Não definido'}")

    if detail["mitigation"]:
        st.markdown(f"**🛡️ Estratégias de Mitigação Sugeridas:**\n\n{detail['mitigation']}")

def render_reports_view(project_id: int, project_name: str):
    st.subheader(f"📈 Relatórios Gerenciais — {project_name}")
    st.caption("Indicadores agrupados por categoria e exposição registrada.")

    df_rep = get_category_report(project_id)
    if df_rep.empty:
        st.info("Sem dados disponíveis para relatório.")
    else:
        st.dataframe(df_rep, use_container_width=True, hide_index=True)

    st.download_button(
        "📥 Baixar Relatório Completo (CSV)",
        data=export_register_csv(project_id),
        file_name=f"relatorio_riscos_{project_name.lower().replace(' ', '_')}.csv",
        mime="text/csv",
        type="primary",
    )
