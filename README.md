# CivicLens

CivicLens est un projet académique de signalement et de suivi des incidents urbains. Cette première version fournit le point de contrôle HTTP de l’API et sa chaîne de construction.

Installer les dépendances avec `python -m pip install -r requirements.txt`. Démarrer l’API avec `python -m uvicorn app:app`, puis consulter `http://localhost:8000/healthz`.

Lancer les tests avec `python -m unittest discover -s tests`.

## Publication de l’image

Lancer le workflow **Publish image** depuis la branche `main`. Il utilise une identité Azure fédérée et publie le tag correspondant au SHA du commit. Le digest est inscrit dans le résumé de l’exécution.

Configurer les variables GitHub Actions `ACR_NAME`, `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` et `AZURE_SUBSCRIPTION_ID` avec les identifiants de l’infrastructure Azure.
