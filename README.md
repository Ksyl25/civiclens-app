# CivicLens

CivicLens est un projet académique de signalement et de suivi des incidents urbains. Cette première version fournit le point de contrôle HTTP de l’API et sa chaîne de construction.

Installer les dépendances avec `python -m pip install -r requirements.txt`. Démarrer l’API avec `python -m uvicorn app:app`, puis consulter `http://localhost:8000/healthz`.

Lancer les tests avec `python -m unittest discover -s tests`.
