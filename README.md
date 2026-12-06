# CivicLens

CivicLens est un projet académique de signalement et de suivi des incidents urbains. Une photo suffit. Azure AI Vision décrit ce qu’elle montre et fournit des mots-clés. Le citoyen peut compléter sa propre note et sa déclaration de gravité avant ou après l’envoi, puis retrouver sa fiche avec un lien privé.

La carte publique affiche les signalements actifs géolocalisés dans la métropole lilloise et explicitement publiés par leur auteur. Les points sont arrondis avant affichage. Les exemples fictifs restent séparés des compteurs publics. Le clic sur un point ouvre sa fiche avec la photo et les descriptions. Les [crédits des photos](public/demo/CREDITS.md) précisent les sources et les licences.

L’espace `/gestion` permet à l’équipe autorisée de consulter les signalements et d’enregistrer le passage de **Nouveau** à **En cours** puis **Résolu**. Le code de gestion est conservé dans Azure Key Vault. Les photos envoyées restent dans Blob privé, avec des routes contrôlées pour consulter la fiche privée ou une photo explicitement publiée.

Avec Python 3.12, installer les dépendances via `python -m pip install -r requirements.txt`. Démarrer l’API avec `python -m uvicorn app:app`, puis consulter `http://localhost:8000/` ou `/healthz`. Le parcours complet utilise les identités managées Azure et l’environnement défini dans le [dépôt infrastructure](https://github.com/Ksyl25/civiclens-infra).

Lancer les tests avec `python -m unittest discover -s tests`.

## Publication de l’image

Lancer le workflow **Publish image** depuis la branche `main`. Il utilise une identité Azure fédérée et publie le tag correspondant au SHA du commit. Le digest est inscrit dans le résumé de l’exécution.

Configurer les variables GitHub Actions `ACR_NAME`, `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` et `AZURE_SUBSCRIPTION_ID` avec les identifiants de l’infrastructure Azure.
