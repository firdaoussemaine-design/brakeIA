from __future__ import annotations

from pathlib import Path
import warnings
import joblib
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st


def _csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        try:
            return pd.read_csv(path, sep=';')
        except Exception:
            return pd.DataFrame()


def _model(path: Path):
    if not path.exists():
        return None, f"Modèle absent : {path.name}"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            return joblib.load(path), None
    except Exception as exc:
        return None, f"Modèle non chargeable ({path.name}) : {type(exc).__name__}: {exc}"


def render_production(root: Path):
    """Stable native Production workspace; avoids executing the fragile legacy UI."""
    base = root / 'legacy_apps' / 'production'
    data_dir, model_dir = base / 'data_filtree', base / 'models'
    all_df = _csv(data_dir / 'data_clean_all.csv')
    daily = _csv(data_dir / 'production_journaliere_kpi.csv')
    lots = _csv(data_dir / 'kpi_par_lot.csv')
    benchmark = _csv(data_dir / 'ml_benchmark_results.csv')
    pred_files = {
        'DTV – finition': _csv(data_dir / 'predictions_finish_turning_DTV_Final_um.csv'),
        'Faux-rond – finition': _csv(data_dir / 'predictions_finish_turning_Lateral_Runout_Final_um.csv'),
        'DTV – rectification': _csv(data_dir / 'predictions_grinding_DTV_Final_um.csv'),
        'Faux-rond – rectification': _csv(data_dir / 'predictions_grinding_Lateral_Runout_Final_um.csv'),
    }

    st.title('Production | SmartBrake')
    st.caption('Pilotage de fabrication, suivi des lots et simulation prédictive')
    if all_df.empty:
        st.error('Le fichier data_clean_all.csv est absent ou illisible. Vérifie legacy_apps/production/data_filtree/.')
        st.info('Les autres onglets restent accessibles dès que les fichiers CSV originaux sont restaurés.')
        return

    for col in ['Production_Date', 'Date']:
        if col in all_df.columns:
            all_df[col] = pd.to_datetime(all_df[col], errors='coerce')
        if col in daily.columns:
            daily[col] = pd.to_datetime(daily[col], errors='coerce')

    refs = sorted(all_df.get('Product_Reference', pd.Series(dtype=str)).dropna().astype(str).unique().tolist())
    chosen = st.multiselect('Références produits', refs, default=refs, key='prod_refs_filter')
    filtered = all_df[all_df['Product_Reference'].astype(str).isin(chosen)].copy() if 'Product_Reference' in all_df.columns else all_df.copy()
    daily_f = daily[daily['Product_Reference'].astype(str).isin(chosen)].copy() if not daily.empty and 'Product_Reference' in daily.columns else daily.copy()

    def numeric(col):
        return pd.to_numeric(filtered[col], errors='coerce') if col in filtered.columns else pd.Series(dtype=float)

    volume = len(filtered)
    cycle = numeric('RoughTurn_CycleTime_s')
    cadence = 3600 / cycle.replace(0, np.nan).mean() if cycle.notna().any() else np.nan
    dtv = numeric('DTV_Final_um')
    runout = numeric('Lateral_Runout_Final_um')
    scrap = ((dtv > 9.5) | (runout > 35)).mean() * 100 if len(filtered) and (dtv.notna().any() or runout.notna().any()) else np.nan
    tool = numeric('RoughTurn_ToolCycles_since_change')

    k = st.columns(5)
    k[0].metric('Pièces analysées', f'{volume:,}')
    k[1].metric('Cadence estimée', f'{cadence:.1f} pcs/h' if pd.notna(cadence) else 'N/D')
    k[2].metric('DTV moyen', f'{dtv.mean():.2f} µm' if dtv.notna().any() else 'N/D')
    k[3].metric('Faux-rond moyen', f'{runout.mean():.2f} µm' if runout.notna().any() else 'N/D')
    k[4].metric('Taux hors seuil estimé', f'{scrap:.2f} %' if pd.notna(scrap) else 'N/D')

    tab1, tab2, tab3 = st.tabs(['Suivi & KPI', 'Analyse des lots', 'Prédictions & modèles'])
    with tab1:
        a, b = st.columns(2)
        with a:
            if not daily_f.empty and {'Date', 'Production_Journaliere'}.issubset(daily_f.columns):
                st.plotly_chart(px.line(daily_f, x='Date', y='Production_Journaliere', color='Product_Reference' if 'Product_Reference' in daily_f.columns else None, markers=True, title='Production journalière'), use_container_width=True)
            else:
                st.info('Les données journalières ne sont pas disponibles.')
        with b:
            if {'RoughTurn_ToolCycles_since_change', 'DTV_Final_um'}.issubset(filtered.columns):
                sample = filtered.sample(min(1500, len(filtered)), random_state=42) if len(filtered) else filtered
                st.plotly_chart(px.scatter(sample, x='RoughTurn_ToolCycles_since_change', y='DTV_Final_um', color='Product_Reference' if 'Product_Reference' in sample.columns else None, title='Usure outil vs DTV'), use_container_width=True)
            else:
                st.info('Colonnes nécessaires à l’analyse usure/DTV absentes.')
        st.subheader('Données de production')
        st.dataframe(filtered.head(500), use_container_width=True, hide_index=True)
        st.download_button('Exporter les données filtrées (CSV)', filtered.to_csv(index=False).encode('utf-8-sig'), 'production_fil tree.csv'.replace(' ', ''), 'text/csv')

    with tab2:
        if not lots.empty:
            lot_view = lots.copy()
            if chosen and 'Product_Reference' in lot_view.columns:
                lot_view = lot_view[lot_view['Product_Reference'].astype(str).isin(chosen)]
            st.dataframe(lot_view, use_container_width=True, hide_index=True)
            if 'Nb_Pieces' in lot_view.columns and 'Lot_ID' in lot_view.columns:
                st.plotly_chart(px.bar(lot_view.head(40), x='Lot_ID', y='Nb_Pieces', color='Product_Reference' if 'Product_Reference' in lot_view.columns else None, title='Volume par lot'), use_container_width=True)
        else:
            st.info('Fichier KPI par lot indisponible.')

    with tab3:
        st.subheader('Résultats prédictifs enregistrés')
        for label, frame in pred_files.items():
            with st.expander(label):
                if frame.empty: st.info('Aucun fichier de prédictions disponible.')
                else: st.dataframe(frame.head(300), use_container_width=True, hide_index=True)
        st.subheader('Benchmark des modèles')
        if not benchmark.empty:
            st.dataframe(benchmark, use_container_width=True, hide_index=True)
        else:
            st.info('Fichier de benchmark indisponible.')



def render_what_if(root: Path):
    """Render production What-if scenarios inside the Continuous Improvement workspace."""
    base = root / 'legacy_apps' / 'production'
    data_dir, model_dir = base / 'data_filtree', base / 'models'
    st.subheader('What-if Simulation | Amélioration des paramètres de production')
    st.caption("Testez virtuellement différents paramètres de fabrication et observez leur effet prédictif sur la qualité des disques de frein.")
    route = st.radio('Procédé à simuler', ['Finition (finish_turning)', 'Rectification (grinding)'], horizontal=True, key='ci_whatif_route')
    route_key = 'finish_turning' if route.startswith('Finition') else 'grinding'
    route_df = _csv(data_dir / f'data_{route_key}.csv')
    if route_df.empty:
        st.warning(f'Données du procédé {route_key} indisponibles.')
        return
    refs = sorted(route_df.get('Product_Reference', pd.Series(dtype=str)).dropna().astype(str).unique().tolist())
    ref = st.selectbox('Référence produit', refs, key='ci_whatif_ref') if refs else None
    subset = route_df[route_df['Product_Reference'].astype(str) == str(ref)].copy() if ref is not None else route_df.copy()
    if subset.empty:
        st.warning('Aucune donnée disponible pour cette référence.')
        return
    excluded = {'Piece_ID','Lot_ID','Casting_Batch_ID','Production_Date','Split','DTV_Final_um','Lateral_Runout_Final_um','Parallelism_Final_um','Surface_Roughness_Final_Ra_um','Dynamic_Unbalance_Final_gmm','RoughTurn_CuttingSpeed_m_min'}
    features = [c for c in subset.columns if c not in excluded]
    row = {}
    for col in features:
        series = subset[col]
        if pd.api.types.is_numeric_dtype(series):
            median = pd.to_numeric(series, errors='coerce').median()
            row[col] = float(median) if pd.notna(median) else 0.0
        else:
            modes = series.dropna().astype(str).mode()
            row[col] = modes.iloc[0] if not modes.empty else ''
    controls = [c for c in ['RoughTurn_SpindleSpeed_rpm','RoughTurn_Feed_mm_rev','RoughTurn_ToolCycles_since_change','Clamping_Force_kN','Finish_SpindleSpeed_Setpoint','GrindingWheel_Cycles_since_dressing'] if c in row and pd.api.types.is_numeric_dtype(subset[c])]
    if controls:
        st.markdown('**Paramètres à modifier**')
        st.caption('Les autres variables sont fixées à la médiane ou à la modalité la plus fréquente des données historiques.')
        cols = st.columns(2)
        for i, col in enumerate(controls):
            values = pd.to_numeric(subset[col], errors='coerce').dropna()
            if values.empty: continue
            low, high = float(values.quantile(.01)), float(values.quantile(.99))
            if not np.isfinite(low) or not np.isfinite(high) or high <= low: continue
            default = float(np.clip(row[col], low, high))
            with cols[i % 2]:
                row[col] = st.slider(col.replace('_',' '), low, high, default, key=f'ci_whatif_{route_key}_{col}')
    input_df = pd.DataFrame([row])
    specs = [('DTV_Final_um','DTV final prédit',9.5),('Lateral_Runout_Final_um','Faux-rond latéral prédit',35.0)]
    predictions, errors = [], []
    for target, label, limit in specs:
        candidates = sorted(model_dir.glob(f'{route_key}_{target}_*.joblib'))
        candidates = sorted(candidates, key=lambda p: ('XGBoost' in p.name, p.name))
        loaded = error = None
        for candidate in candidates:
            loaded, error = _model(candidate)
            if loaded is not None: break
        if loaded is None:
            errors.append(f'{label}: {error or "aucun modèle trouvé"}')
            continue
        try:
            expected = list(getattr(loaded, 'feature_names_in_', features))
            missing = [c for c in expected if c not in input_df.columns]
            if missing:
                errors.append(f'{label}: variables absentes ({", ".join(missing[:5])})')
                continue
            value = float(np.asarray(loaded.predict(input_df.reindex(columns=expected)))[0])
            predictions.append((label,value,limit))
        except Exception as exc:
            errors.append(f'{label}: prédiction impossible ({type(exc).__name__}: {exc})')
    if predictions:
        metric_cols = st.columns(len(predictions))
        for i,(label,value,limit) in enumerate(predictions):
            metric_cols[i].metric(label,f'{value:.2f} µm',delta=f'{value-limit:+.2f} µm vs seuil',delta_color='inverse')
        if len(predictions)==2:
            if all(value<=limit for _,value,limit in predictions): st.success('Résultat indicatif : paramètres dans les seuils définis.')
            else: st.error('Résultat indicatif : risque de non-conformité détecté.')
        else: st.info("Résultat partiel : un seul modèle est disponible. Aucun verdict global de conformité n'est affiché.")
    if errors:
        with st.expander('Détails des modèles non disponibles'):
            for err in errors: st.warning(err)
    st.caption("Simulation indicative basée sur les modèles enregistrés. Elle aide à identifier des pistes d'amélioration, mais ne remplace pas un essai industriel ni la validation du responsable de production.")
