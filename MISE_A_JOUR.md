# Mise à jour backend + admin (rapport de test 2026-12)

Ce que cette version change (résumé) :

| Zone | Changement |
|------|------------|
| Backend | `USER_LOGIN` unique (migration `014_user_login_unique`), recherche produit sans accents, images redimensionnées à l'upload + cache 24 h, mauvais mot de passe actuel → **400** (et non 401), filtre commandes « En attente » = `pending` + `validated`, e-mails de commande sans lien « Voir ma commande » |
| Admin | pages en pleine largeur, `USER_LOGIN` visible/recherchable dans Utilisateurs, filtre « En attente » en double supprimé, titre de fiche sans « null », infobulles sur les flèches de pagination |
| Nouveau | `scripts/optimize_uploads.py` (réduit les images déjà stockées), `scripts/verify_update.py` (contrôle après mise à jour) |

> Les noms de conteneurs/volumes ci-dessous sont ceux de `docker-compose.prod.yml`
> (`backend-api-1`, volume `uploads_data`). Adaptez-les si votre serveur diffère (`docker ps`, `docker volume ls`).

## 0. Avant de commencer — sauvegardes (obligatoire)

Sur le serveur :

```bash
# Base SQL Server (adapter le nom du conteneur : docker ps | grep mssql)
docker exec <conteneur-mssql> /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$DB_PASSWORD" -C \
  -Q "BACKUP DATABASE mymadec TO DISK='/var/opt/mssql/data/mymadec_avant_maj.bak' WITH INIT"

# Images uploadées (volume Docker)
docker run --rm -v "$(docker volume ls -q | grep uploads_data | head -1)":/data -v "$PWD":/backup alpine \
  tar czf /backup/uploads-avant-maj.tgz -C /data .
```

La migration `014` **refuse de s'exécuter** s'il existe deux utilisateurs avec le même `user_login`
(message : `Fix duplicate users.user_login before migrating`). Vérifier avant :

```sql
SELECT user_login, COUNT(*) FROM users WHERE user_login IS NOT NULL GROUP BY user_login HAVING COUNT(*) > 1;
```

## 1. Backend

```bash
cd /root/my-madec/backend          # dossier du déploiement
git pull origin main               # ou : .\scripts\deploy-vps.ps1 -KeyPath <clé> depuis Windows
docker compose -f docker-compose.prod.yml up -d --build api
docker logs -f backend-api-1       # attendre "Running Alembic migrations" puis "Application startup complete"
```

Les migrations (`alembic upgrade head`) se lancent toutes seules au démarrage du conteneur
(`scripts/docker-entrypoint.sh`). Pour vérifier la version de la base :

```bash
docker exec backend-api-1 alembic current      # doit afficher 014_user_login_unique (head)
```

## 2. Images déjà stockées (réduit la taille et corrige la lenteur d'affichage)

```bash
# Simulation : liste ce qui serait réduit, ne modifie rien
docker exec backend-api-1 python -m scripts.optimize_uploads
# Application (après la sauvegarde du point 0)
docker exec backend-api-1 python -m scripts.optimize_uploads --apply
```

## 3. Admin (interface web)

Construit sur la machine de build puis copié dans nginx (`/var/www/html`) :

```bash
cd mymadec-admin-panel-frontend
npm ci
VITE_API_URL=/api/v1 npm run build
tar -czf dist.tar.gz dist && scp dist.tar.gz root@<serveur>:/root/my-madec/frontend/
# sur le serveur :
cd /root/my-madec/frontend && tar -xzf dist.tar.gz
rm -rf /var/www/html/* && cp -r dist/* /var/www/html/ && nginx -t && systemctl reload nginx
```

## 4. Vérification automatique

Depuis n'importe quel PC (Python 3.10+, aucune dépendance) :

```bash
python mymadec-backend/scripts/verify_update.py --api http://<serveur>:8000 --admin http://<serveur>:8034 \
    --login <USER_LOGIN admin> --password '<mot de passe>'
```

Le script contrôle : API vivante, routes protégées présentes, connexion par `USER_LOGIN`,
toutes les données lues par l'app mobile et l'admin, images servies et légères, et le nouveau
comportement « mauvais mot de passe → 400 ». Code de sortie `0` = tout est bon.
Sans `--login`, seuls les contrôles sans connexion sont faits.
(Limite d'essais de connexion : 5 par minute — ne pas le lancer en boucle.)

## 5. Retour arrière

* Backend : redéployer le commit précédent ; si la migration `014` a été appliquée,
  `docker exec backend-api-1 alembic downgrade 013_sessions_idempotency`.
* Base : restaurer `mymadec_avant_maj.bak`. Images : `tar xzf uploads-avant-maj.tgz` dans le volume.
* Admin : recopier l'ancien `dist` dans `/var/www/html`.

## 6. Ordre avec l'ETL et le mobile

1. Backend (+ migration) → 2. ETL (voir `MADEC-ETL/MISE_A_JOUR.md`) → 3. nouvelle version de l'app mobile.
L'ETL envoie `USER_LOGIN` : le backend doit être migré **avant**.

## 7. Ajouts de la mise à jour suivante (cartes, mise à jour de l'app, e-mail de réinitialisation)

| Nouveauté | À faire |
|-----------|---------|
| Table `saved_cards` + routes `/cards` (migration `015_saved_cards`) | rien : `alembic upgrade head` tourne seul au démarrage. Seuls le libellé, la marque et les **4 derniers chiffres** sont stockés |
| `GET /api/v1/mobile/app-update` (public) et `PUT /api/v1/settings/app-update` (admin) | par défaut `0.0.0` = aucune mise à jour demandée. Pour en demander une : `PUT` avec `latest_version`, `min_version`, `force_update`, `play_store_url` |
| E-mail « mot de passe oublié » | le bouton ouvre une page https (`/api/v1/mobile/open-reset`) qui lance l'application (`mymadec://`), car Gmail bloque les liens `mymadec://` |

### SMTP (adresse expéditeur de tous les e-mails)

L'expéditeur est `SMTP_USER`. Le fichier `.env` du serveur est **réécrit à chaque déploiement** à partir des
*GitHub Secrets* : modifier le `.env` à la main ne sert à rien. Changer les secrets `SMTP_HOST`, `SMTP_PORT`,
`SMTP_USER`, `SMTP_PASSWORD`, puis relancer le déploiement du backend.

* `SMTP_TLS=true` = STARTTLS (port 587). Pour du SSL direct (port 465 ou 10843) il faut **`SMTP_TLS=false`**.
* Tester avant : `python scripts/test_smtp.py --host mail.madec.ma --port 465 --user mymadec@madec.ma`
  (demande le mot de passe au clavier, n'envoie rien). À lancer sur le serveur si le port n'est ouvert que pour lui.
* Après changement : `docker compose -f docker-compose.prod.yml up -d --force-recreate api`
  (un simple `restart` ne relit pas le `.env`).
