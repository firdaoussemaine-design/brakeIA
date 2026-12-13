from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd
import streamlit as st

def render_logistics_simulation(root: Path):
    """Reuse the original Supply Chain delay-prediction model in the CI workspace."""
    logistics_dir = root / "legacy_apps" / "logistique"
    if str(logistics_dir) not in sys.path:
        sys.path.insert(0, str(logistics_dir))
    try:
        from delay_prediction import load_orders, load_model, predict_orders, supplier_delay_history
        orders = load_orders()
        st.subheader("Simulation / prédiction des retards fournisseurs")
        st.caption(
            "Réutilise le modèle Machine Learning de Logistique pour tester le périmètre "
            "des commandes en attente et anticiper les retards."
        )
        if "Supplier_ID" not in orders.columns:
            st.error("La colonne Supplier_ID est absente du fichier de commandes.")
            return
        suppliers = sorted(orders["Supplier_ID"].dropna().unique().tolist())
        scope = st.selectbox("Fournisseur à analyser", ["Tous les fournisseurs"] + suppliers,
                             key="ci_logistics_supplier")
        supplier_id = None if scope == "Tous les fournisseurs" else scope
        if st.button("Lancer la simulation des retards", key="ci_run_logistics_sim"):
            try:
                model = load_model()
                results = predict_orders(orders=orders, model=model, supplier_id=supplier_id)
                st.session_state["ci_logistics_results"] = results
                st.session_state["ci_logistics_scope"] = scope
            except Exception as exc:
                st.error(f"Impossible d'exécuter le modèle logistique : {exc}")
        results = st.session_state.get("ci_logistics_results")
        if results is not None and st.session_state.get("ci_logistics_scope") == scope:
            if results.empty:
                st.info("Aucune commande marquée A_predire pour ce périmètre.")
            else:
                counts = results["Evaluation_Risque"].value_counts()
                risk_order = ["RISQUE ELEVE", "A SURVEILLER", "FAIBLE RETARD", "LIVRAISON ANTICIPEE"]
                metric_cols = st.columns(4)
                for col, level in zip(metric_cols, risk_order):
                    col.metric(level.title(), int(counts.get(level, 0)))
                st.dataframe(results, use_container_width=True, hide_index=True)
                st.bar_chart(results.set_index("Order_ID")[["Retard_Predit_Jours"]], height=280)
                st.download_button(
                    "Télécharger les résultats (Excel)",
                    data=_excel_bytes({"Predictions": results}),
                    file_name="BRAKEGUARD_Simulation_Logistique.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="ci_dl_logistics_sim"
                )
        with st.expander("Historique réel des retards fournisseurs"):
            history = supplier_delay_history(orders=orders)
            if supplier_id:
                history = history[history["Supplier_ID"] == supplier_id]
            st.dataframe(history, use_container_width=True, hide_index=True)
    except Exception as exc:
        st.error(f"Module de simulation logistique indisponible : {exc}")

def _excel_bytes(sheets):
    from io import BytesIO
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            if isinstance(frame, pd.DataFrame):
                safe = (frame if not frame.empty else pd.DataFrame({"Information": ["Aucune donnée disponible"]}))
                safe.to_excel(writer, index=False, sheet_name=name[:31])
    return output.getvalue()
