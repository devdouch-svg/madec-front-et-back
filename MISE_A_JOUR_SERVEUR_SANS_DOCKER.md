# Mise à jour complète d'un serveur sans Docker (Windows)

Pour un serveur où le backend, l'admin, l'ETL et l'application mobile tournent **sans Docker**.
Ordre obligatoire : **sauvegarde → backend → admin → ETL → vérification → mobile**.
Le nouveau mobile suppose un backend à jour (cartes, erreur 400 sur mauvais mot de passe, etc.).

| Projet | Dépôt | Contenu de cette mise à jour |
|--------|-------|------------------------------|
| backend + admin | `madec-front-et-back` | `USER_LOGIN`, cartes enregistrées, `/mobile/app-update`, e-mail de réinitialisation qui ouvre l'app, images allégées |
| ETL | `MADEC-ETL` | envoi de `user_login`, statuts de commande, `verify_update.py` |
| mobile | `madec-mobile` | déconnexion, Recommander, détail commande, fiche produit, numéro de téléphone, recherche sans accents… |

Dans la suite, `<backend>`, `<etl>` et `<mobile>` sont les dossiers des trois dépôts sur le serveur / le poste de build.

## 0. Sauvegardes (ne pas commencer sans)

```sql
BACKUP DATABASE mymadec TO DISK='D:\backup\avant_maj.bak' WITH INIT
```
```powershell
Copy-Item <backend>\mymadec-backend\uploads D:\backup\uploads-avant-maj -Recurse
```

Vérifier qu'aucun `user_login` n'est en double (sinon la migration `014` s'arrête avec
`Fix duplicate users.user_login before migrating`). Le résultat doit être vide :

```sql
SELECT user_login, COUNT(*) FROM users WHERE user_login IS NOT NULL GROUP BY user_login HAVING COUNT(*) > 1
```

## 1. Backend

```powershell
cd <backend>\mymadec-backend
git pull origin main
.\.venv\Scripts\Activate.ps1
py -3 -m pip install -r requirements.txt
py -3 -m alembic upgrade head
py -3 -m alembic current            # doit afficher 015_saved_cards (head)
```

**SMTP** : renseigner dans le `.env` du backend (jamais dans git), puis tester avant de redémarrer.

```
SMTP_HOST=mail.madec.ma
SMTP_PORT=465
SMTP_USER=mymadec@madec.ma
SMTP_PASSWORD=<mot de passe>
SMTP_TLS=false
```

* `SMTP_TLS=true` = STARTTLS (port 587). Pour du SSL direct (465, ou le port indiqué par l'hébergeur de la messagerie)
  il faut `SMTP_TLS=false`.
* Test (le mot de passe est demandé au clavier, aucun e-mail n'est envoyé) :
  `py -3 scripts\test_smtp.py --host mail.madec.ma --port 465 --user mymadec@madec.ma`
* L'expéditeur de tous les e-mails est `SMTP_USER`.

Redémarrer le processus (service NSSM, tâche planifiée ou terminal), **sans `--reload`** :

```powershell
py -3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
# service NSSM : nssm restart <nom-du-service>
```

Alléger les images déjà stockées (à faire après la sauvegarde) :

```powershell
py -3 -m scripts.optimize_uploads            # simulation, ne modifie rien
py -3 -m scripts.optimize_uploads --apply
```

## 2. Admin (interface web)

```powershell
cd <backend>\mymadec-admin-panel-frontend
npm ci
$env:VITE_API_URL = "/api/v1"; npm run build
```

Copier le contenu de `dist` dans le dossier servi par le serveur web (nginx / IIS) en remplaçant l'ancien.

## 3. ETL

```powershell
cd <etl>
git pull origin main
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python verify_update.py --tests
```

Puis redémarrer le service de l'ETL (`python main.py`).

**USER_LOGIN** : les utilisateurs déjà exportés (`PROGRESSLEVEL = 10`) ne sont pas renvoyés, leur `user_login` reste vide
côté backend (la connexion par matricule ou e-mail continue de marcher). Pour les renvoyer, en accord avec le client
(cela modifie sa base intermédiaire) :

```sql
UPDATE USERS SET PROGRESSLEVEL = 0 WHERE USER_LOGIN IS NOT NULL
```

## 4. Vérification

Depuis n'importe quel poste (Python 3.10+, aucune dépendance) :

```powershell
python mymadec-backend/scripts/verify_update.py --api http://<serveur>:8000 --admin http://<serveur>:<port-admin> --login <ADMIN> --password '<mot de passe>'
```

Tout doit être `[OK]` (limite de 5 connexions par minute : ne pas le relancer en boucle).
Tester aussi « Mot de passe oublié » depuis le mobile : l'e-mail doit venir de `mymadec@madec.ma` et son bouton
ouvre une page avec « Ouvrir l'application ».

## 5. Application mobile

```powershell
cd <mobile>
git pull origin main
```

1. Augmenter la version dans `pubspec.yaml` (`version: 1.0.0+7` → `1.0.1+8`) ; le nombre après `+` doit croître à chaque APK.
2. Placer `android/app/google-services.json` du projet Firebase de l'app **`com.mymadec.mobile`** (non versionné).
3. Construire l'APK :
   ```powershell
   .\scripts\build_apk.ps1 -ApiBaseUrl "http://<serveur>:8000" -MediaBaseUrl "http://<serveur>:<port-media>"
   ```
   Résultat : `build\app\outputs\flutter-apk\myMadec.apk` (détails et dépannage : `BUILD_APK.md` du dépôt mobile).
4. Si le serveur n'est pas `194.164.72.226` et reste en HTTP, ajouter son adresse dans
   `android/app/src/main/res/xml/network_security_config.xml`, sinon l'app ne pourra pas se connecter. HTTPS recommandé.
5. Installer l'APK sur les téléphones (désinstaller d'abord si l'ancienne version a une autre signature).
6. Optionnel, inviter à la mise à jour (jeton administrateur) :
   ```
   PUT /api/v1/settings/app-update
   {"latest_version": "1.0.1", "min_version": "1.0.0", "force_update": false, "message_fr": "Nouvelle version disponible"}
   ```

## Retour arrière

* Code : revenir au commit précédent du dépôt concerné, puis redémarrer.
* Base : `py -3 -m alembic downgrade 014_user_login_unique` retire la table des cartes ;
  pour tout restaurer, utiliser `avant_maj.bak` et le dossier `uploads` sauvegardé.
* Le backend est indisponible quelques secondes au redémarrage : choisir un moment calme.

Voir aussi `MISE_A_JOUR.md` (variante Docker) dans ce dépôt, `MADEC-ETL/MISE_A_JOUR.md` et `madec-mobile/BUILD_APK.md`.
