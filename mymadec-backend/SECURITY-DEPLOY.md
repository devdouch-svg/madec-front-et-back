# Avant de déployer la branche `security/audit-fixes`

## Obligatoire

| Action | Pourquoi |
|--------|----------|
| Ajouter le secret GitHub `VPS_KNOWN_HOSTS` (sortie de `ssh-keyscan <hôte>`, empreinte vérifiée sur le serveur) dans les dépôts backend et frontend | Le déploiement refuse désormais un hôte SSH inconnu |
| Vérifier `APP_SECRET_KEY` (32 caractères minimum) | Inchangé, mais requis |
| Sauvegarder la base, puis laisser `alembic upgrade head` appliquer `013_sessions_idempotency` | Nouvelles tables `auth_sessions` et `order_requests` |
| Prévenir les utilisateurs | Tous les jetons existants sont refusés : chacun doit se reconnecter une fois |

## Changements de comportement

- `DEBUG` et `SEED_DEMO` sont refusés hors développement. Le workflow écrit `DEBUG=false` et `ENABLE_DOCS=false` (les secrets du même nom ne sont plus lus).
- `TrustServerCertificate` vaut `no` par défaut. Le workflow écrit `DB_TRUST_SERVER_CERTIFICATE=true` car le conteneur SQL a un certificat auto-signé.
- Le lien de réinitialisation expire après 30 minutes (`PASSWORD_RESET_TOKEN_EXPIRE_MINUTES`).
- 10 échecs de connexion sur un même identifiant en 15 minutes le bloquent temporairement.
- L'ETL ne peut plus créer, modifier ni désactiver un compte `admin` ou `gestionnaire`.
- `X-Forwarded-For` n'est accepté que depuis `FORWARDED_ALLOW_IPS` (réseaux Docker par défaut). Si tous les clients partagent la même limite de débit, vérifier l'adresse source vue par l'API.

## À vérifier sur le serveur (non fait par le code)

1. **HTTPS** : certificat sur nginx, puis `ALLOWED_ORIGINS` / `FRONTEND_BASE_URL` en `https://`, puis ajouter `API_BIND=127.0.0.1` au `.env` généré par le workflow (et adapter son étape « Health check », qui interroge le port 8000 depuis l'extérieur) et fermer les ports 8000 et 1433 au public. À faire avant de publier la nouvelle application mobile.
2. Si le secret `DEBUG` a un jour valu `true`, des comptes de démonstration à mot de passe connu ont pu être créés : les désactiver et changer le mot de passe admin.
3. Les journaux antérieurs peuvent contenir le mot de passe admin initial ou le jeton ETL : les changer.
4. Remplacer le compte SQL `sa` par un compte applicatif à droits limités.
5. Le plafond et l'idempotence s'appuient sur `UPDLOCK, HOLDLOCK` : les tests tournent sur SQLite, donc tester deux commandes simultanées sur un SQL Server de recette.
