import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from services.risk_service import get_project_metrics, get_consolidated_metrics

COLORS = {
    "Alto": "#F43F5E",
    "Médio": "#F59E0B",
    "Baixo": "#10B981",
    "Sem classificação": "#38BDF8",
    "Pendente": "#64748B",
}

def _kpi_card(label: str, value: int, border_color: str, hint: str = ""):
    st.markdown(
        f"""
        <div style="
            background: linear-gradient(145deg, #0F172A, #142941);
            border: 1px solid rgba(0, 212, 255, 0.15);
            border-top: 4px solid {border_color};
            border-radius: 14px;
            padding: 18px 20px;
            margin-bottom: 10px;
        ">
            <div style="color: #94A3B8; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">
                {label}
            </div>
            <div style="color: #F8FAFC; font-size: 32px; font-weight: 800; margin: 4px 0;">
                {value}
            </div>
            <div style="color: #64748B; font-size: 12px;">
                {hint}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

def render_project_dashboard(project_id: int, project_name: str):
    st.subheader(f"📊 Painel Executivo — {project_name}")
    st.caption("Visão consolidada da exposição e situação do tratamento dos riscos do projeto selecionado.")

    data = get_project_metrics(project_id)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        _kpi_card("Riscos Mapeados", data["total"], "#00D4FF", "Total no catálogo do projeto")
    with c2:
        _kpi_card("Com Avaliação", data["assessed"], "#10B981", "Diagnóstico concluído")
    with c3:
        _kpi_card("Pendentes", data["pending"], "#F59E0B", "Aguardando análise")
    with c4:
        _kpi_card("Classificados Altos", data["high"], "#F43F5E", "Atenção prioritária")

    st.markdown("---")
    col_left, col_right = st.columns([1, 1.3])

    with col_left:
        st.markdown("#### Distribuição por Classificação")
        order = ["Alto", "Médio", "Baixo", "Sem classificação", "Pendente"]
        dist_map = {r["rating"]: r["qty"] for r in data["distribution"]}
        df_dist = pd.DataFrame([
            {
                "Nível": lvl,
                "Quantidade": dist_map.get(lvl, 0),
                "Participação": f"{(dist_map.get(lvl, 0) / data['total'] * 100):.1f}%" if data["total"] else "0.0%",
            }
            for lvl in order
        ])
        fig = px.bar(
            df_dist,
            x="Nível",
            y="Quantidade",
            color="Nível",
            color_discrete_map=COLORS,
            text="Quantidade",
        )
        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font_color="#E2E8F0",
            showlegend=False,
            height=300,
            margin=dict(l=10, r=10, t=10, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(df_dist, use_container_width=True, hide_index=True)

    with col_right:
        st.markdown("#### Riscos que Merecem Atenção")
        df_top = data["top_risks"]
        if df_top.empty:
            st.info("Nenhum risco registrado para este projeto.")
        else:
            st.dataframe(
                df_top,
                use_container_width=True,
                hide_index=True,
                height=475,
            )


def render_consolidated_dashboard():
    st.subheader("🌐 Visão Consolidada do Portfólio")
    st.caption("Panorama executivo global de todos os projetos cadastrados.")

    data = get_consolidated_metrics()

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        _kpi_card("Projetos", data["projects"], "#00D4FF", "Ativos no portfólio")
    with c2:
        _kpi_card("Riscos Mapeados", data["risks"], "#10B981", "Total consolidado")
    with c3:
        _kpi_card("Pendentes", data["pending"], "#F59E0B", "Aguardando avaliação")
    with c4:
        _kpi_card("Riscos Altos", data["high"], "#F43F5E", "Atenção prioritária")
    with c5:
        _kpi_card("Planos Atrasados", data["late"], "#8B5CF6", "Prazo ultrapassado")

    st.markdown("#### Desempenho por Projeto")
    df_proj = data["by_project"]
    if not df_proj.empty:
        st.dataframe(
            df_proj.drop(columns=["id"], errors="ignore"),
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("---")
    col_a, col_b = st.columns([1.4, 1])

    with col_a:
        st.markdown("#### Exposição por Projeto")
        if not df_proj.empty:
            fig_proj = go.Figure()
            for col_name, color in [("Alto", "#F43F5E"), ("Médio", "#F59E0B"), ("Baixo", "#10B981"), ("Pendentes", "#64748B")]:
                fig_proj.add_trace(
                    go.Bar(
                        name=col_name,
                        y=df_proj["Projeto"],
                        x=df_proj[col_name],
                        orientation="h",
                        marker_color=color,
                        text=df_proj[col_name],
                        textposition="inside",
                    )
                )
            fig_proj.update_layout(
                barmode="stack",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font_color="#E2E8F0",
                height=320,
                margin=dict(l=10, r=10, t=10, b=10),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_proj, use_container_width=True)

    with col_b:
        st.markdown("#### Situação dos Planos de Ação")
        df_plans = data["plans_status"]
        if df_plans.empty:
            st.info("Nenhum plano de ação cadastrado.")
        else:
            fig_donut = px.pie(
                df_plans,
                names="Status",
                values="Quantidade",
                hole=0.55,
                color_discrete_sequence=["#10B981", "#00D4FF", "#F59E0B", "#F43F5E", "#8B5CF6"],
            )
            fig_donut.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                font_color="#E2E8F0",
                height=320,
                margin=dict(l=10, r=10, t=10, b=10),
            )
            st.plotly_chart(fig_donut, use_container_width=True)

    st.markdown("#### Categorias com Maior Concentração de Riscos")
    df_cat = data["by_category"]
    if not df_cat.empty:
        fig_cat = px.bar(
            df_cat,
            x="Total",
            y="Categoria",
            orientation="h",
            text="Total",
            color_discrete_sequence=["#00D4FF"],
        )
        fig_cat.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font_color="#E2E8F0",
            yaxis=dict(autorange="reversed"),
            height=300,
            margin=dict(l=10, r=10, t=10, b=10),
        )
        st.plotly_chart(fig_cat, use_container_width=True)
