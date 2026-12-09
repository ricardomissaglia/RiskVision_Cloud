import streamlit as st
from services.database import initialize, has_turso_secrets, check_admin_password, is_admin
from services.risk_service import list_projects
from views.dashboard import render_project_dashboard, render_consolidated_dashboard
from views.register import render_register_view
from views.plans import render_plans_view
from views.catalog import render_catalog_view, render_reports_view
from views.projects import render_projects_view

st.set_page_config(
    page_title="RiskVision | Gestão Integrada de Riscos",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

initialize()

st.markdown(
    """
    <style>
        .block-container { padding-top: 3.5rem; padding-bottom: 2rem; }
        .rv-header {
            background: linear-gradient(135deg, #0F172A 0%, #142941 100%);
            border: 1px solid rgba(0, 212, 255, 0.25);
            border-radius: 16px;
            padding: 18px 26px;
            margin-top: 0.5rem;
            margin-bottom: 22px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
        }
        .rv-title { font-size: 24px; font-weight: 800; color: #00D4FF; letter-spacing: 0.5px; }
        .rv-sub { font-size: 13px; color: #94A3B8; font-weight: 600; text-transform: uppercase; letter-spacing: 0.8px; }
        .rv-brand { font-size: 15px; font-weight: 700; color: #F8FAFC; }
    </style>
    <div class="rv-header">
        <div>
            <div class="rv-title">◈ RISK VISION</div>
            <div class="rv-sub">Gestão Integrada de Riscos de Projetos</div>
        </div>
        <div class="rv-brand">
            Missaglia's ® <span style="color:#F06B7B;">❤</span> <span style="color:#E7BD65;">🔑</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

projects = list_projects()
if not projects:
    st.error("Nenhum projeto encontrado na base de dados.")
    st.stop()

proj_options = {f"{p['name']} ({p['number'] or 'sem número'})": p for p in projects}

with st.sidebar:
    st.markdown("### 🎯 Projeto Ativo")
    selected_proj_label = st.selectbox(
        "Selecione o projeto:",
        list(proj_options.keys()),
        label_visibility="collapsed",
    )
    active_project = proj_options[selected_proj_label]
    st.caption(f"Última atualização: {active_project['last_update'] or 'Não informada'}")

    st.markdown("---")
    st.markdown("### 🧭 Navegação")
    page = st.radio(
        "Ir para:",
        [
            "📊 Painel Executivo",
            "🌐 Visão Consolidada",
            "📋 Registro de Riscos",
            "✅ Planos de Ação",
            "📚 Catálogo de Riscos",
            "📈 Relatórios",
            "🗂️ Projetos",
        ],
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.markdown("### 🔐 Controle de Edição")
    if is_admin():
        st.success("Modo Administrador ativo")
        if st.button("🔒 Bloquear Edição", use_container_width=True):
            st.session_state["is_admin"] = False
            st.rerun()
    else:
        st.info("Modo Visitante (Somente Leitura)")
        pwd = st.text_input("Senha de Admin:", type="password", placeholder="Digite para editar...")
        if st.button("🔓 Desbloquear Edição", use_container_width=True):
            if check_admin_password(pwd):
                st.session_state["is_admin"] = True
                st.rerun()
            else:
                st.error("Senha incorreta.")

    st.markdown("---")
    mode_label = "☁️ Turso Cloud (Edge)" if has_turso_secrets() else "💻 SQLite Local"
    st.caption(f"**Base de Dados:** {mode_label}")

pid = active_project["id"]
pname = active_project["name"]

if page == "📊 Painel Executivo":
    render_project_dashboard(pid, pname)
elif page == "🌐 Visão Consolidada":
    render_consolidated_dashboard()
elif page == "📋 Registro de Riscos":
    render_register_view(pid, pname)
elif page == "✅ Planos de Ação":
    render_plans_view(pid, pname)
elif page == "📚 Catálogo de Riscos":
    render_catalog_view()
elif page == "📈 Relatórios":
    render_reports_view(pid, pname)
elif page == "🗂️ Projetos":
    render_projects_view()


#.\.venv\Scripts\Activate.ps1
