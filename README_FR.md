# BRAKEGUARD 360° — Portail intégré

## Démarrage Windows
1. Extraire complètement le dossier `BRAKEGUARD_360`.
2. Installer Python 3.10 ou plus récent.
3. Ouvrir CMD dans ce dossier.
4. Exécuter :

```bash
python -m venv .venv
.venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m streamlit run app.py
```

Ouvrir `http://localhost:8501`.

## Fonctions intégrées
- **Production / SmartBrake** : suivi KPI, graphiques, modèles DTV et faux-rond, What-if sur les paramètres de ligne et flux inter-départements. Le simulateur vérifie maintenant la disponibilité des données, des références et des deux modèles avant prédiction.
- **Qualité / BrakeGuard AI** : formulaire de caractérisation, prédiction des caractéristiques finales, décision de conformité, historique et explication SHAP lorsque disponible. Les fichiers `brakeguard_metadata.joblib` et `brakeguard_artifacts.joblib` sont conservés dans le dossier du module.
- **Maintenance / INDUSTRIA 180** : dashboard, surveillance, saisie manuelle, prédiction Random Forest, alertes et historique.
- **Logistique / Supply Chain** : traçabilité, lots, diagnostic, rappel, analyse d'impact et prédiction de retard selon les modules présents.
- **Amélioration continue** : analyses et simulations originales, gestion des actions, centre transversal des alertes, création d'actions depuis une alerte.
- **Direction générale** : navigation limitée à la vue consolidée, alertes globales et historique/rapports exportables en Excel.

## Alertes transversales
Le portail détecte les dépassements de seuils à partir des colonnes réellement présentes dans les jeux de données (ex. DTV > 9,5 µm, Lateral Runout > 35 µm, usure outil > 180 cycles) et repère des alertes textuelles dans certaines colonnes de maintenance/logistique. Les alertes sont enregistrées sans doublons et visibles dans Amélioration continue et dans l'espace Direction. Une alerte automatique reflète une règle de détection sur les fichiers chargés : elle ne remplace pas une alarme temps réel issue d'un automate/ERP.

## Fichiers et modèles
- `legacy_apps/` conserve les scripts, modèles et fichiers métier des départements.
- `data/source/` contient les copies centralisées des fichiers de données.
- `storage/` contient la base SQLite locale des incidents, alertes et actions.
- `legacy_apps/production1.rar` est conservé comme archive source complémentaire. Le module Production exécutable livré est `legacy_apps/production/app.py` et ses dossiers `data_filtree/` et `models/`.

## Limites à connaître avant une mise en production
- Les modules d'origine sont intégrés dans le portail mais conservent encore certains stockages/fichiers locaux indépendants. Une synchronisation transactionnelle complète de toutes les écritures entre les cinq départements reste à réaliser.
- SQLite convient à une démonstration sur un seul poste. Pour un déploiement partagé, migrer vers PostgreSQL, mettre en place authentification réelle, autorisations côté serveur, sauvegardes, journal d'audit et tests multi-utilisateurs.
- Le sélecteur de profil est un mode de démonstration, pas un contrôle d'accès sécurisé. Le profil Directeur général n'affiche que les trois espaces Direction, mais la sécurité réelle nécessite une authentification serveur.
- Les prédictions dépendent des versions des bibliothèques et des formats des modèles fournis. Si un modèle ne se charge pas, l'application doit afficher l'erreur du module; il faut alors ajuster les versions ou réentraîner le modèle avec l'environnement d'origine.
- L'archive `production1.rar` est incluse comme référence; l'extraction complète de cette archive RAR n'a pas été validée dans l'environnement de préparation.
- Une vérification syntaxique Python est effectuée sur les scripts. Le test interactif de toutes les pages Streamlit doit encore être exécuté sur le PC cible après installation des dépendances.
