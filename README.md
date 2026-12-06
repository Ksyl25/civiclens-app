# CivicLens

CivicLens est un projet académique de signalement et de suivi des incidents urbains. Le formulaire envoie une photo et une description, avec une position facultative. Le citoyen retrouve son signalement via un lien privé. Il peut confirmer ou corriger la suggestion puis suivre l’état de l’intervention.

L’espace `/gestion` permet à l’équipe autorisée de consulter les signalements, voir leurs positions sur une carte, et enregistrer le passage de **Nouveau** à **En cours** puis **Résolu**. Le code de gestion est conservé dans Azure Key Vault. La photo reste dans un conteneur Blob privé.

Avec Python 3.12, installer les dépendances via `python -m pip install -r requirements.txt`. Démarrer l’API avec `python -m uvicorn app:app`, puis consulter `http://localhost:8000/` ou `/healthz`. Le parcours complet utilise les identités managées Azure et l’environnement défini dans le [dépôt infrastructure](https://github.com/Ksyl25/civiclens-infra).

Lancer les tests avec `python -m unittest discover -s tests`.

## Publication de l’image

Lancer le workflow **Publish image** depuis la branche `main`. Il utilise une identité Azure fédérée et publie le tag correspondant au SHA du commit. Le digest est inscrit dans le résumé de l’exécution.

Configurer les variables GitHub Actions `ACR_NAME`, `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` et `AZURE_SUBSCRIPTION_ID` avec les identifiants de l’infrastructure Azure.
