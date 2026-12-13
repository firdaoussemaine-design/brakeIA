from __future__ import annotations
import sqlite3
import os
import sys
import traceback
from pathlib import Path
from datetime import datetime
import pandas as pd
import streamlit as st
import plotly.express as px

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data' / 'source'
DB = ROOT / 'storage' / 'brakeguard_local.db'
DB.parent.mkdir(parents=True, exist_ok=True)

st.set_page_config(page_title='BRAKEGUARD 360°', page_icon='⚙️', layout='wide')

# ---------- Style ----------
st.markdown('''<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');
html,body,[class*="css"]{font-family:'DM Sans',sans-serif}
.stApp{background:#F4F7FA;color:#203447}
[data-testid="stSidebar"]{background:#17364B}
[data-testid="stSidebar"] *{color:#F2F6F8}
.block-container{max-width:1500px;padding-top:1.5rem}
[data-testid="stMetric"]{background:white;border:1px solid #E4EAF0;border-radius:13px;padding:15px}
.hero{background:linear-gradient(120deg,#17364B,#246B70);padding:24px;border-radius:18px;color:white;margin-bottom:18px}
.hero h1{color:white!important;margin:0;font-size:2rem}
.hero p{color:#D9E8EA;margin:.4rem 0 0 0}
.note{background:#EAF2F7;border-left:4px solid #287C83;padding:12px 15px;border-radius:8px;color:#244354}
.small{color:#748493;font-size:.85rem}
</style>''', unsafe_allow_html=True)

# ---------- Database ----------
def db():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.execute('''CREATE TABLE IF NOT EXISTS incidents (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, source_department TEXT NOT NULL,
        affected_departments TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL,
        description TEXT, lot_id TEXT, machine_id TEXT, owner TEXT, created_at TEXT NOT NULL
    )''')
    con.execute('''CREATE TABLE IF NOT EXISTS global_alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, signature TEXT UNIQUE, department TEXT NOT NULL,
        title TEXT NOT NULL, severity TEXT NOT NULL, details TEXT, status TEXT NOT NULL DEFAULT 'Ouverte',
        created_at TEXT NOT NULL, source TEXT
    )''')
    con.execute('''CREATE TABLE IF NOT EXISTS improvement_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, department TEXT NOT NULL,
        owner TEXT, priority TEXT, status TEXT NOT NULL, due_date TEXT, incident_id INTEGER,
        created_at TEXT NOT NULL
    )''')
    con.commit()
    return con

@st.cache_data(show_spinner=False)
def read_excel(path: str, sheet_name=0):
    p = Path(path)
    if not p.exists(): return pd.DataFrame()
    try: return pd.read_excel(p, sheet_name=sheet_name)
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=5, show_spinner=False)
def read_csv(path: str):
    p = Path(path)
    if not p.exists(): return pd.DataFrame()
    try: return pd.read_csv(p)
    except Exception:
        try: return pd.read_csv(p, sep=';')
        except Exception: return pd.DataFrame()

def first_nonempty(*frames):
    for f in frames:
        if isinstance(f, pd.DataFrame) and not f.empty: return f
    return pd.DataFrame()

# Known project files supplied in the archive
quality_book = DATA / 'BrakeGuard_Dataset_Train_Test.xlsx'
production_book = DATA / 'projet.xlsx'
maintenance_book = DATA / 'dataset.xlsx'
logistics_book = DATA / 'BrakeGuard_Tracabilite.xlsx'
logistics_ml_book = DATA / 'BrakeGuard_Delay_Prediction (3).xlsx'
actions_book = DATA / 'fiches_actions.xlsx'

quality_df = first_nonempty(read_excel(str(quality_book), 'Dataset_Complet'), read_excel(str(production_book), 'Dataset_Complet'))
production_df = first_nonempty(read_excel(str(production_book), 'Dataset_Complet'), read_excel(str(quality_book), 'Dataset_Complet'))
production_integrated_df = read_csv(str(ROOT / 'legacy_apps' / 'production' / 'data_filtree' / 'data_clean_all.csv'))
production_daily_df = read_csv(str(ROOT / 'legacy_apps' / 'production' / 'data_filtree' / 'production_journaliere_kpi.csv'))
maintenance_df = read_excel(str(maintenance_book), 'Maintenance')
maintenance_history_path = ROOT / 'legacy_apps' / 'maintenance' / 'historique_automatique.csv'
maintenance_history = read_csv(str(maintenance_history_path if maintenance_history_path.exists() else DATA / 'historique_automatique.csv'))
maintenance_manual_path = ROOT / 'legacy_apps' / 'maintenance' / 'historique_manuel.csv'
maintenance_manual_history = read_csv(str(maintenance_manual_path))
logistics_lots = read_excel(str(logistics_book), 'Lots_Production')
logistics_orders = read_excel(str(logistics_ml_book), 'Commandes_ML')
logistics_stock = read_excel(str(logistics_book), 'Stocks')
actions_existing = read_excel(str(actions_book), 0)

# ---------- Helpers ----------
def metric(label, value, help_text=None):
    st.metric(label, value, help=help_text)

def show_df(df, label, max_rows=300):
    if df is None or df.empty:
        st.info(f'Aucune donnée disponible pour {label} dans les fichiers importés.')
    else:
        st.caption(f'{len(df):,} lignes · {len(df.columns)} colonnes')
        st.dataframe(df.head(max_rows), use_container_width=True, hide_index=True)

def count_unique(df, col):
    return int(df[col].nunique()) if not df.empty and col in df.columns else 0


def run_original_department_app(department: str, script_name: str):
    """Execute a department's original Streamlit app inside the central portal.

    Original files are preserved and executed from their own directory so their
    relative data/model paths continue to work. Only the nested page_config call
    is suppressed because the central portal already configured the page.
    """
    module_dir = ROOT / 'legacy_apps' / department
    script = module_dir / script_name
    if not script.exists():
        st.error(f"Application originale introuvable : {script}")
        return

    st.markdown('<div class="note">Module métier original intégré dans BRAKEGUARD 360°. Les fonctionnalités et la navigation du département sont conservées.</div>', unsafe_allow_html=True)
    old_cwd = os.getcwd()
    old_path = list(sys.path)
    original_page_config = st.set_page_config
    try:
        os.chdir(module_dir)
        if str(module_dir) not in sys.path:
            sys.path.insert(0, str(module_dir))
        st.set_page_config = lambda *args, **kwargs: None
        namespace = {'__name__': '__main__', '__file__': str(script)}
        source = script.read_text(encoding='utf-8-sig')
        # The Amelioration app was designed as a standalone Streamlit page and
        # injects broad global CSS selectors (html/body/.stApp/sidebar). When
        # embedded, those rules override the central portal theme. Reuse the
        # portal's existing theme for this module while preserving all its
        # Python logic, widgets, navigation, simulations and data operations.
        if department == 'amelioration':
            import re
            source, removed = re.subn(
                r'st\.markdown\(\s*(["\']){3}\s*<style>.*?</style>\s*\1{3}\s*,\s*unsafe_allow_html\s*=\s*True\s*\)',
                '# Standalone Amelioration CSS omitted when embedded in BRAKEGUARD 360°;\n'
                '# the central portal theme is used instead.\n',
                source,
                count=1,
                flags=re.DOTALL,
            )
            if removed != 1:
                st.warning('Le style autonome du module Amélioration n’a pas été isolé automatiquement.')
        exec(compile(source, str(script), 'exec'), namespace)
    except Exception as exc:
        st.error(f"Le module {department} n'a pas pu être chargé.")
        st.exception(exc)
        st.caption("Les fichiers d'origine sont conservés dans legacy_apps. Vérifier les dépendances et chemins de données du module.")
    finally:
        st.set_page_config = original_page_config
        os.chdir(old_cwd)
        sys.path[:] = old_path

def department_page(title, description, df, secondary=None):
    st.title(title)
    st.caption(description)
    if not df.empty:
        c1,c2,c3 = st.columns(3)
        metric('Enregistrements', f'{len(df):,}')
        metric('Variables', len(df.columns))
        metric('Valeurs manquantes', f'{int(df.isna().sum().sum()):,}')
        st.subheader('Données opérationnelles')
        show_df(df, title)
        if secondary is not None and not secondary.empty:
            st.subheader('Données complémentaires')
            show_df(secondary, 'complément')
    else:
        st.warning('Le fichier source attendu est absent ou ne contient pas cette feuille.')


def make_department_excel(sheets):
    """Build an in-memory Excel workbook with one or more department history sheets."""
    from io import BytesIO
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        for sheet_name, frame in sheets.items():
            if not isinstance(frame, pd.DataFrame):
                continue
            export_df = frame.copy()
            if export_df.empty:
                export_df = pd.DataFrame({'Information': ['Aucune donnée disponible dans la source chargée']})
            export_df.to_excel(writer, index=False, sheet_name=sheet_name[:31])
    return output.getvalue()

def department_history_exports(con):
    """Return historical source tables grouped by department for director downloads."""
    incidents = pd.read_sql_query("SELECT * FROM incidents ORDER BY id DESC", con)
    alerts = pd.read_sql_query("SELECT * FROM global_alerts ORDER BY id DESC", con)
    actions_db = pd.read_sql_query("SELECT * FROM improvement_actions ORDER BY id DESC", con)
    return {
        'Production': {
            'Historique_Production': production_integrated_df if not production_integrated_df.empty else production_df,
            'KPI_Journaliers': production_daily_df,
        },
        'Qualite': {
            'Historique_Qualite': quality_df,
        },
        'Maintenance': {
            'Historique_Automatique': maintenance_history if not maintenance_history.empty else pd.DataFrame(),
            'Historique_Manuel': maintenance_manual_history,
            'Donnees_Maintenance': maintenance_df,
            'Historique_Pannes': read_excel(str(maintenance_book), 'Historique_pannes'),
        },
        'Logistique': {
            'Commandes_Historiques': logistics_orders,
            'Lots_Production': logistics_lots,
            'Stocks': logistics_stock,
        },
        'Amelioration_Continue': {
            'Fiches_Actions_Source': actions_existing,
            'Actions_Suivies': actions_db,
            'Alertes': alerts[alerts['department'].astype(str).str.lower().eq('amélioration continue')] if not alerts.empty else pd.DataFrame(),
            'Incidents': incidents[incidents['affected_departments'].astype(str).str.contains('Amélioration continue', case=False, na=False)] if not incidents.empty else pd.DataFrame(),
        }
    }

# ---------- Alertes transversales automatiques ----------
def register_alert(department, title, severity, details, source):
    signature = f"{department}|{title}|{source}"
    con = db()
    con.execute("INSERT OR IGNORE INTO global_alerts(signature,department,title,severity,details,status,created_at,source) VALUES(?,?,?,?,?,'Ouverte',?,?)",
                (signature, department, title, severity, str(details)[:1200], datetime.now().isoformat(timespec='seconds'), source))
    con.commit()

def sync_department_alerts():
    # Production: dépassements des seuils de qualité / usure outil détectés dans les données de fabrication.
    prod = production_integrated_df if not production_integrated_df.empty else production_df
    if not prod.empty:
        if 'DTV_Final_um' in prod.columns:
            n = int((pd.to_numeric(prod['DTV_Final_um'], errors='coerce') > 9.5).sum())
            if n: register_alert('Production', f'{n} pièce(s) au-dessus du seuil DTV', 'Haute', f'{n} enregistrements avec DTV > 9.5 µm.', 'data production / DTV')
        if 'Lateral_Runout_Final_um' in prod.columns:
            n = int((pd.to_numeric(prod['Lateral_Runout_Final_um'], errors='coerce') > 35).sum())
            if n: register_alert('Production', f'{n} pièce(s) au-dessus du seuil de faux-rond', 'Haute', f'{n} enregistrements avec Lateral Runout > 35 µm.', 'data production / runout')
        if 'RoughTurn_ToolCycles_since_change' in prod.columns:
            n = int((pd.to_numeric(prod['RoughTurn_ToolCycles_since_change'], errors='coerce') > 180).sum())
            if n: register_alert('Maintenance', f'{n} pièce(s) avec usure outil élevée', 'Moyenne', f'{n} enregistrements dépassent 180 cycles outil.', 'data production / tool cycles')
    # Qualité: défauts présents dans la base métier.
    if not quality_df.empty:
        for col, limit, label in [('DTV_Final_um', 9.5, 'DTV'), ('Lateral_Runout_Final_um', 35, 'Lateral Runout')]:
            if col in quality_df.columns:
                n = int((pd.to_numeric(quality_df[col], errors='coerce') > limit).sum())
                if n: register_alert('Qualité', f'Non-conformités {label}: {n}', 'Haute', f'{n} valeur(s) dépassent le seuil {limit}.', f'qualité / {col}')
    # Maintenance: le modèle fournit Failure_Probability en pourcentage et Prediction binaire.
    maint = maintenance_history if not maintenance_history.empty else maintenance_df
    if not maint.empty:
        if 'Failure_Probability' in maint.columns:
            probs = pd.to_numeric(maint['Failure_Probability'], errors='coerce')
            n = int((probs >= 70).sum())
            if n: register_alert('Maintenance', f'{n} mesure(s) avec risque de panne élevé', 'Critique', f'{n} mesures ont une probabilité de panne >= 70%.', 'INDUSTRIA 180 / Failure_Probability')
        if 'Prediction' in maint.columns:
            pred = pd.to_numeric(maint['Prediction'], errors='coerce')
            n = int((pred == 1).sum())
            if n: register_alert('Maintenance', f'{n} prédiction(s) de panne', 'Haute', f'{n} enregistrements sont classés à risque par le modèle Random Forest.', 'INDUSTRIA 180 / Prediction')
        for col in maint.columns:
            low = str(col).lower()
            if any(k in low for k in ['alert','anomal','risk','risque']):
                vals = maint[col].astype(str).str.lower()
                n = int(vals.str.contains('alert|anomal|high|élev|crit|failure|panne', regex=True).sum())
                if n: register_alert('Maintenance', f'Alertes détectées dans {col}: {n}', 'Haute', f'{n} ligne(s) signalées par la colonne {col}.', f'maintenance / {col}')
    # Logistique: Is_Late est un indicateur numérique, Delay_Days contient le retard réel.
    if not logistics_orders.empty:
        if 'Is_Late' in logistics_orders.columns:
            late = pd.to_numeric(logistics_orders['Is_Late'], errors='coerce')
            n = int((late == 1).sum())
            if n: register_alert('Logistique', f'{n} commande(s) livrée(s) en retard', 'Haute', f'{n} commandes sont marquées Is_Late=1.', 'Supply Chain / Is_Late')
        if 'Delay_Days' in logistics_orders.columns:
            delay = pd.to_numeric(logistics_orders['Delay_Days'], errors='coerce')
            n = int((delay > 0).sum())
            if n: register_alert('Logistique', f'{n} commande(s) avec retard constaté', 'Moyenne', f'{n} commandes ont Delay_Days > 0.', 'Supply Chain / Delay_Days')
        for col in logistics_orders.columns:
            low = str(col).lower()
            if any(k in low for k in ['risk','risque','status','statut']):
                vals = logistics_orders[col].astype(str).str.lower()
                n = int(vals.str.contains('late|retard|risk|risque|delayed|en retard', regex=True).sum())
                if n: register_alert('Logistique', f'Commandes à risque/retard: {n}', 'Moyenne', f'{n} commande(s) repérées dans {col}.', f'logistique / {col}')
    # Amélioration continue: actions qui ne sont pas encore terminées.
    if not actions_existing.empty and 'Statut' in actions_existing.columns:
        pending = int((~actions_existing['Statut'].astype(str).str.lower().isin(['terminée','terminee','clôturée','cloturee','completed'])).sum())
        if pending: register_alert('Amélioration continue', f'{pending} action(s) d’amélioration à suivre', 'Moyenne', f'{pending} actions sont encore ouvertes ou planifiées dans le registre fourni.', 'fiches_actions.xlsx / Statut')

sync_department_alerts()

# ---------- Sidebar ----------
st.sidebar.markdown('## ⚙️ BRAKEGUARD 360°')
st.sidebar.caption('Plateforme intégrée de pilotage industriel')
role = st.sidebar.selectbox('Profil de démonstration', ['Directeur général','Responsable Production','Responsable Qualité','Responsable Maintenance','Responsable Logistique','Responsable Amélioration continue','Administrateur'])
menu_all = ['Vue Direction','Alertes globales','Historique & rapports','Production','Qualité','Maintenance','Logistique','Amélioration continue','Incidents transversaux','Catalogue des données']
role_to_menu = {
    'Directeur général': ['Vue Direction','Alertes globales','Historique & rapports'],
    'Responsable Production': ['Production','Incidents transversaux'],
    'Responsable Qualité': ['Qualité','Incidents transversaux'],
    'Responsable Maintenance': ['Maintenance','Incidents transversaux'],
    'Responsable Logistique': ['Logistique','Incidents transversaux'],
    'Responsable Amélioration continue': ['Amélioration continue','Incidents transversaux'],
    'Administrateur': menu_all,
}
allowed = role_to_menu[role]
page = st.sidebar.radio('Navigation', allowed)
st.sidebar.divider()
st.sidebar.caption('Prototype d’intégration · données locales')
if role != 'Directeur général':
    st.sidebar.warning('Profil de démonstration : authentification et autorisations serveur à sécuriser avant déploiement multi-utilisateur.')

# ---------- Pages ----------
if page == 'Vue Direction':
    st.markdown('<div class="hero"><h1>BRAKEGUARD 360°</h1><p>Vue consolidée des départements · Fabrication de disques de frein</p></div>', unsafe_allow_html=True)
    st.markdown('<div class="note">Cette version rassemble les sources disponibles et propose un premier espace transversal. Les KPI sont calculés uniquement lorsque les colonnes nécessaires sont présentes dans les fichiers importés.</div>', unsafe_allow_html=True)
    con = db()
    incidents_n = con.execute('SELECT COUNT(*) FROM incidents').fetchone()[0]
    open_inc = con.execute("SELECT COUNT(*) FROM incidents WHERE status != 'Clôturé'").fetchone()[0]
    actions_n = con.execute('SELECT COUNT(*) FROM improvement_actions').fetchone()[0]
    alerts_n = con.execute("SELECT COUNT(*) FROM global_alerts WHERE status='Ouverte'").fetchone()[0]
    c = st.columns(5)
    c[0].metric('Pièces Production', f'{len(production_integrated_df) if not production_integrated_df.empty else len(production_df):,}')
    c[1].metric('Lignes Qualité', f'{len(quality_df):,}')
    c[2].metric('Mesures Maintenance', f'{len(maintenance_df):,}')
    c[3].metric('Commandes Logistique', f'{len(logistics_orders):,}')
    c[4].metric('Incidents ouverts', open_inc)
    st.metric('Alertes globales ouvertes', alerts_n)
    st.subheader('Disponibilité des sources')
    status = pd.DataFrame([
        ['Production', 'SmartBrake / data_clean_all.csv' if not production_integrated_df.empty else ('projet.xlsx / Dataset_Complet' if not production_df.empty else 'Source à vérifier'), len(production_integrated_df) if not production_integrated_df.empty else len(production_df)],
        ['Qualité', 'BrakeGuard_Dataset_Train_Test.xlsx / Dataset_Complet' if not quality_df.empty else 'Source à vérifier', len(quality_df)],
        ['Maintenance', 'dataset.xlsx / Maintenance' if not maintenance_df.empty else 'Source à vérifier', len(maintenance_df)],
        ['Logistique', 'BrakeGuard_Tracabilite.xlsx + fichier prédiction' if not logistics_lots.empty or not logistics_orders.empty else 'Source à vérifier', len(logistics_orders)+len(logistics_lots)],
        ['Amélioration continue', 'fiches_actions.xlsx' if not actions_existing.empty else 'Source à vérifier', len(actions_existing)],
    ], columns=['Département','Source détectée','Enregistrements'])
    st.dataframe(status, use_container_width=True, hide_index=True)
    st.subheader('Alertes récentes de tous les départements')
    show_df(pd.read_sql_query('SELECT department,title,severity,status,created_at FROM global_alerts ORDER BY id DESC LIMIT 12', con), 'alertes')
    st.subheader('Incidents transversaux récents')
    recent = pd.read_sql_query('SELECT id,title,source_department,affected_departments,priority,status,created_at FROM incidents ORDER BY id DESC LIMIT 8', con)
    show_df(recent, 'incidents')
    st.caption('Les valeurs ci-dessus reflètent les fichiers présents dans le dossier. Elles ne constituent pas une certification de la qualité ou de l’origine métier des données.')

elif page == 'Alertes globales':
    st.title('Centre des alertes — tous les départements')
    con = db()
    alerts = pd.read_sql_query('SELECT id,department AS Département,title AS Alerte,severity AS Priorité,status AS Statut,details AS Détails,created_at AS Date,source AS Source FROM global_alerts ORDER BY id DESC', con)
    if alerts.empty: st.success('Aucune alerte enregistrée dans les sources actuellement chargées.')
    else:
        a,b,c = st.columns(3)
        a.metric('Total alertes', len(alerts)); b.metric('Ouvertes', int((alerts['Statut']=='Ouverte').sum())); c.metric('Critiques / hautes', int(alerts['Priorité'].isin(['Critique','Haute']).sum()))
        st.dataframe(alerts, use_container_width=True, hide_index=True)
        with st.form('director_alert_update'):
            ids = alerts['id'].tolist()
            alert_id = st.selectbox('Alerte à traiter', ids, format_func=lambda x: f"ALT-{x:04d} · {alerts.loc[alerts.id==x,'Alerte'].iloc[0]}")
            status_new = st.selectbox('Statut', ['Ouverte','En cours','Résolue'])
            if st.form_submit_button('Mettre à jour'):
                con.execute('UPDATE global_alerts SET status=? WHERE id=?',(status_new,int(alert_id))); con.commit(); st.rerun()

elif page == 'Historique & rapports':
    st.title('Historique et rapports de l’entreprise')
    con = db()
    incidents = pd.read_sql_query('SELECT * FROM incidents ORDER BY id DESC', con)
    alerts = pd.read_sql_query('SELECT * FROM global_alerts ORDER BY id DESC', con)
    actions = pd.read_sql_query('SELECT * FROM improvement_actions ORDER BY id DESC', con)
    c1,c2,c3 = st.columns(3); c1.metric('Incidents',len(incidents)); c2.metric('Alertes',len(alerts)); c3.metric('Actions',len(actions))
    st.subheader('Synthèse par département')
    summary = pd.DataFrame([
        ['Production', len(production_integrated_df) if not production_integrated_df.empty else len(production_df), int((alerts.department=='Production').sum()) if not alerts.empty else 0],
        ['Qualité', len(quality_df), int((alerts.department=='Qualité').sum()) if not alerts.empty else 0],
        ['Maintenance', len(maintenance_history) if not maintenance_history.empty else len(maintenance_df), int((alerts.department=='Maintenance').sum()) if not alerts.empty else 0],
        ['Logistique', len(logistics_orders)+len(logistics_lots), int((alerts.department=='Logistique').sum()) if not alerts.empty else 0],
        ['Amélioration continue', len(actions_existing), int((alerts.department=='Amélioration continue').sum()) if not alerts.empty else 0],
    ],columns=['Département','Enregistrements disponibles','Alertes'])
    st.dataframe(summary,use_container_width=True,hide_index=True)
    st.subheader('Historique des incidents'); show_df(incidents,'incidents')
    st.subheader('Historique des alertes'); show_df(alerts,'alertes')
    st.subheader('Historique des actions'); show_df(actions,'actions')
    from io import BytesIO
    output=BytesIO()
    with pd.ExcelWriter(output,engine='openpyxl') as writer:
        summary.to_excel(writer,index=False,sheet_name='Synthese')
        incidents.to_excel(writer,index=False,sheet_name='Incidents')
        alerts.to_excel(writer,index=False,sheet_name='Alertes')
        actions.to_excel(writer,index=False,sheet_name='Actions')
    st.download_button('Télécharger le rapport global (Excel)',data=output.getvalue(),file_name=f"BRAKEGUARD_Rapport_{datetime.now():%Y%m%d_%H%M}.xlsx",mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

    st.divider()
    st.subheader('Exports Excel historiques par département')
    st.caption("Chaque classeur regroupe les historiques disponibles dans les fichiers sources et les suivis enregistrés dans BRAKEGUARD.")
    exports = department_history_exports(con)
    export_cols = st.columns(3)
    export_names = [
        ('Production', 'BRAKEGUARD_Historique_Production.xlsx'),
        ('Qualite', 'BRAKEGUARD_Historique_Qualite.xlsx'),
        ('Maintenance', 'BRAKEGUARD_Historique_Maintenance.xlsx'),
        ('Logistique', 'BRAKEGUARD_Historique_Logistique.xlsx'),
        ('Amelioration_Continue', 'BRAKEGUARD_Historique_Amelioration_Continue.xlsx'),
    ]
    for idx, (dept_key, filename) in enumerate(export_names):
        sheets = exports[dept_key]
        row_count = sum(len(df) for df in sheets.values() if isinstance(df, pd.DataFrame))
        with export_cols[idx % 3]:
            st.download_button(
                f"Télécharger {dept_key.replace('_', ' ')}",
                data=make_department_excel(sheets),
                file_name=filename,
                mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                key=f"director_export_{dept_key}"
            )
            st.caption(f"{row_count:,} lignes historiques disponibles")


elif page == 'Production':
    # Module Production remplacé par une interface native plus robuste.
    # Les données et modèles originaux sont conservés ; l'ancien app.py n'est plus exécuté.
    from production_module import render_production
    render_production(ROOT)

elif page == 'Qualité':
    run_original_department_app('qualite', 'brakeguard_app.py')

elif page == 'Maintenance':
    run_original_department_app('maintenance', 'app,,,,.py')

elif page == 'Logistique':
    run_original_department_app('logistique', 'app.py')

elif page == 'Amélioration continue':
    st.title('Centre transversal des alertes et de l’amélioration')
    st.caption('Les alertes issues de Production, Qualité, Maintenance et Logistique sont regroupées ici pour affectation et suivi.')

    from production_module import render_what_if
    with st.expander('What-if Simulation | Tester des scénarios d’amélioration', expanded=True):
        render_what_if(ROOT)

    with st.expander('Simulation Logistique | Anticiper les retards fournisseurs', expanded=False):
        from logistics_simulation_module import render_logistics_simulation
        render_logistics_simulation(ROOT)
    con = db()
    alerts = pd.read_sql_query('SELECT * FROM global_alerts ORDER BY id DESC', con)
    show_df(alerts, 'alertes transversales')
    with st.expander('Déclarer une alerte manuelle'):
        with st.form('manual_alert_form'):
            dept = st.selectbox('Département', ['Production','Qualité','Maintenance','Logistique','Amélioration continue'])
            title_alert = st.text_input('Intitulé')
            severity_alert = st.selectbox('Priorité',['Basse','Moyenne','Haute','Critique'])
            detail_alert = st.text_area('Détails')
            if st.form_submit_button('Enregistrer l’alerte'):
                if title_alert.strip(): register_alert(dept,title_alert.strip(),severity_alert,detail_alert,'Déclaration manuelle'); st.success('Alerte enregistrée.'); st.rerun()
    if not alerts.empty:
        with st.expander('Transformer une alerte en action d’amélioration'):
            with st.form('alert_to_action'):
                aid = st.selectbox('Alerte', alerts['id'].tolist(), format_func=lambda x: f"ALT-{x:04d} · {alerts.loc[alerts.id==x,'title'].iloc[0]}")
                action_owner = st.text_input('Responsable de l’action')
                due = st.date_input('Échéance')
                if st.form_submit_button('Créer une action'):
                    row = alerts.loc[alerts.id==aid].iloc[0]
                    con.execute('INSERT INTO improvement_actions(title,department,owner,priority,status,due_date,incident_id,created_at) VALUES(?,?,?,?,?,?,?,?)', (f"Traiter alerte ALT-{int(aid):04d}: {row['title']}", row['department'], action_owner, row['severity'], 'À planifier', str(due), None, datetime.now().isoformat(timespec='seconds')))
                    con.execute("UPDATE global_alerts SET status='En cours' WHERE id=?", (int(aid),)); con.commit(); st.success('Action créée et alerte passée en cours.'); st.rerun()
    st.divider()
    run_original_department_app('amelioration', 'app.py')

elif page == 'Incidents transversaux':
    st.title('Centre des incidents transversaux')
    st.caption('Un événement métier peut concerner plusieurs départements. Les notifications sont suivies dans la base locale du prototype.')
    departments = ['Production','Qualité','Maintenance','Logistique','Amélioration continue']
    with st.form('incident_form'):
        title = st.text_input('Titre de l’incident', placeholder='Ex. Non-conformité détectée sur un lot')
        source = st.selectbox('Département à l’origine',['Production','Qualité','Maintenance','Logistique','Amélioration continue'])
        affected = st.multiselect('Départements concernés',departments,default=['Production','Qualité'])
        priority = st.selectbox('Priorité',['Basse','Moyenne','Haute','Critique'])
        lot_id = st.text_input('Lot_ID (facultatif)')
        machine_id = st.text_input('Machine_ID (facultatif)')
        owner = st.text_input('Responsable du suivi')
        description = st.text_area('Description / contexte')
        ok = st.form_submit_button('Créer l’incident')
        if ok:
            if not title.strip(): st.error('Le titre est obligatoire.')
            elif not affected: st.error('Choisissez au moins un département concerné.')
            else:
                con = db()
                con.execute('INSERT INTO incidents(title,source_department,affected_departments,priority,status,description,lot_id,machine_id,owner,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(title.strip(),source,', '.join(affected),priority,'Ouvert',description,lot_id,machine_id,owner,datetime.now().isoformat(timespec='seconds')))
                con.commit(); st.success('Incident créé. Il est maintenant visible dans le suivi transversal.')
    con = db()
    inc = pd.read_sql_query('SELECT * FROM incidents ORDER BY id DESC',con)
    st.subheader('Registre des incidents')
    show_df(inc,'incidents')
    if not inc.empty:
        chosen = st.selectbox('Mettre à jour le statut de l’incident',inc['id'].tolist(),format_func=lambda x:f"INC-{x:04d} · {inc.loc[inc.id==x,'title'].iloc[0]}")
        new_status = st.selectbox('Nouveau statut',['Ouvert','En cours','En attente','Clôturé'])
        if st.button('Mettre à jour le statut'):
            con.execute('UPDATE incidents SET status=? WHERE id=?',(new_status,int(chosen))); con.commit(); st.success('Statut mis à jour.'); st.rerun()

elif page == 'Catalogue des données':
    st.title('Catalogue des données')
    st.caption('Inventaire des fichiers copiés dans data/source.')
    rows=[]
    for p in sorted(DATA.iterdir()):
        if p.is_file():
            rows.append({'Fichier':p.name,'Format':p.suffix.lower(),'Taille (Mo)':round(p.stat().st_size/1024/1024,2)})
    st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
    st.markdown('**Sources de données chargées dans cette version**')
    for label,df in [('Production SmartBrake',production_integrated_df),('Production projet.xlsx',production_df),('Qualité',quality_df),('Maintenance',maintenance_df),('Commandes Logistique',logistics_orders),('Lots Logistique',logistics_lots),('Actions Amélioration',actions_existing)]:
        st.write(f'- {label} : {len(df)} lignes')
    st.caption('Le module Production SmartBrake et ses fichiers data_filtree sont conservés dans legacy_apps/production.')

st.sidebar.divider()
st.sidebar.caption('BRAKEGUARD 360° · Prototype d’intégration')
