# Mettre EduSecure en production

Ce guide installe EduSecure sur un serveur Linux avec Docker, derrière Nginx en HTTPS. Il faut compter environ une
heure. Toutes les commandes se tapent sur le serveur.

## 1. Ce qu'il faut avant de commencer

- Un serveur Linux (Ubuntu 24.04 ou Debian 13 conseillés) avec au moins 2 processeurs, 4 Go de mémoire et 40 Go
  de disque. Pour quelques centaines d'élèves, c'est largement suffisant.
- Un nom de domaine, par exemple `ecole.example.org`, dont l'enregistrement DNS `A` pointe vers l'adresse IP du
  serveur.
- Un compte SMTP pour envoyer les e-mails « mot de passe oublié » (celui de l'établissement, ou un service comme
  Brevo ou Mailjet).
- Un endroit **hors du serveur** pour ranger les clés et les copies des sauvegardes : un gestionnaire de mots de
  passe pour les clés, un disque externe ou un stockage en ligne pour les sauvegardes.

## 2. Préparer le serveur

```sh
sudo apt update && sudo apt upgrade -y
sudo apt install -y docker.io docker-compose-v2 git certbot ufw
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw enable
sudo usermod -aG docker $USER   # puis se déconnecter et se reconnecter
```

Le pare-feu ne laisse passer que SSH, HTTP et HTTPS. La base de données et l'API Django ne sont jamais exposées.

## 3. Récupérer le code

```sh
sudo mkdir -p /opt/edusecure && sudo chown $USER /opt/edusecure
git clone https://github.com/Overwatch281/edusecure.git /opt/edusecure
cd /opt/edusecure
```

## 4. Remplir la configuration

```sh
cp deploy/.env.example deploy/.env
chmod 600 deploy/.env
nano deploy/.env
```

Chaque ligne du fichier explique comment générer sa valeur. Points importants :

- `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` : longues valeurs aléatoires, jamais réutilisées ailleurs.
- `FIELD_ENCRYPTION_KEY` chiffre les secrets de double authentification. `BACKUP_ENCRYPTION_KEY` chiffre les
  sauvegardes. **Copiez ces deux clés dans votre gestionnaire de mots de passe tout de suite.** Si vous les perdez,
  chacun devra réactiver sa double authentification et les sauvegardes deviendront illisibles.
- `EMAIL_*` : les paramètres SMTP fournis par votre messagerie.

## 5. Obtenir le certificat HTTPS

Nginx n'est pas encore lancé, donc certbot peut utiliser le port 80 directement :

```sh
sudo certbot certonly --standalone -d ecole.example.org --agree-tos -m admin@ecole.example.org
sudo mkdir -p /var/www/certbot
```

Le certificat se renouvelle tous les 90 jours. Le premier est obtenu en mode `--standalone` parce que Nginx ne tourne
pas encore ; ensuite, le port 80 est occupé par Nginx, donc le renouvellement passe par `--webroot` : certbot dépose
son fichier de vérification dans `/var/www/certbot`, que Nginx sert. Pour automatiser le renouvellement sans couper le
site, ajoutez cette tâche avec `sudo crontab -e` :

```
0 3 * * 1 certbot renew --webroot -w /var/www/certbot --quiet && docker compose -f /opt/edusecure/docker-compose.prod.yml --env-file /opt/edusecure/deploy/.env exec nginx nginx -s reload
```

## 6. Démarrer

```sh
docker compose -f docker-compose.prod.yml --env-file deploy/.env up -d --build
docker compose -f docker-compose.prod.yml --env-file deploy/.env ps
```

Les cinq services doivent être `running` : `db`, `backend`, `backup`, `frontend`, `nginx`. Les migrations de la base
s'appliquent au démarrage du backend.

Pour éviter de retaper les options, créez un alias permanent (les étapes suivantes l'utilisent) :

```sh
echo "alias edc='docker compose -f /opt/edusecure/docker-compose.prod.yml --env-file /opt/edusecure/deploy/.env'" >> ~/.bashrc
source ~/.bashrc
```

## 7. Créer le premier administrateur

```sh
edc exec backend python manage.py createsuperuser
```

Ouvrez ensuite `https://ecole.example.org`, connectez-vous, puis :

1. Activez tout de suite la double authentification dans « Sécurité du compte ».
2. Dans Administration, créez l'année scolaire, les départements, les formations, les classes et les matières.
3. Créez les comptes de la direction et des enseignants. Demandez-leur d'activer aussi la double authentification.
4. Ajoutez les élèves, puis les comptes des élèves et des parents.

N'utilisez jamais `seed_demo` en production : il refuse de toute façon de s'exécuter hors du mode développement.

## 8. Vérifier que tout est en ordre

```sh
edc exec backend python manage.py check --deploy      # aucun avertissement attendu
edc exec backend python manage.py backup_create       # une sauvegarde de test
edc exec backend sh -c 'python manage.py backup_verify /data/backups/$(ls -t /data/backups | head -1)'
```

Dans le navigateur, vérifiez que `http://` redirige vers `https://` et que la page « mot de passe oublié » envoie
bien un e-mail.

## 9. Sauvegardes

Le service `backup` fait une sauvegarde chiffrée par jour dans le volume Docker `backups` et garde les 14 dernières.
Une sauvegarde restée sur le serveur ne protège pas d'une panne du serveur : copiez-les ailleurs chaque jour. Par
exemple, vers un autre serveur avec rsync. Le dossier des volumes Docker n'est lisible que par root : ajoutez la tâche
avec `sudo crontab -e` (et une clé SSH pour root vers l'autre serveur) :

```
30 4 * * * rsync -a /var/lib/docker/volumes/edusecure_backups/_data/ sauvegarde@autre-serveur:/sauvegardes/edusecure/
```

Les fichiers sont chiffrés : on peut les copier sur un stockage en ligne sans exposer les données, à condition de
ne jamais y mettre la clé.

**Testez une restauration au moins une fois par trimestre**, sur une machine de test, avec la commande
`backup_restore`. Une sauvegarde jamais restaurée n'est pas une sauvegarde fiable.

Pour restaurer en production (remplace toutes les données ; l'état actuel est sauvegardé juste avant, et les
entrées du journal d'audit postérieures à la sauvegarde sont conservées) :

```sh
edc exec backend python manage.py backup_restore /data/backups/edusecure-AAAAMMJJ-HHMMSS.esbk
```

## 10. Mettre à jour

```sh
cd /opt/edusecure
edc exec backend python manage.py backup_create
git pull
edc up -d --build
```

Les migrations s'appliquent au redémarrage. En cas de problème, revenez à la version précédente avec
`git checkout <ancienne version>` puis `edc up -d --build`, et restaurez la sauvegarde si la base a changé.

## 11. Surveiller

- Chaque jour : le tableau de bord de la direction affiche les connexions échouées et les accès refusés des
  dernières 24 heures. Une hausse soudaine mérite un coup d'œil au journal d'audit.
- Chaque semaine : `edc ps` (tous les services `running`) et `df -h` (espace disque).
- Chaque mois : `sudo apt upgrade` pour le système, puis `edc pull && edc up -d --build` pour les images de base.
- Les journaux des services : `edc logs --tail 200 backend` (ou `frontend`, `nginx`).

## Ce qui protège les données

| Risque | Protection |
| --- | --- |
| Interception sur le réseau | HTTPS obligatoire (TLS 1.2 ou 1.3), HSTS, cookies `Secure` et `HttpOnly` |
| Mot de passe deviné | Argon2id, 12 caractères minimum, mots de passe courants refusés, verrouillage après 5 échecs, limitation de débit dans Nginx et Django |
| Mot de passe volé | Double authentification, alerte de connexion depuis une nouvelle adresse, « déconnecter tous les appareils » |
| Poste laissé ouvert | Déconnexion après 15 minutes d'inactivité, jetons d'accès valables 15 minutes |
| Accès à des données d'autres élèves | Droits vérifiés côté serveur pour chaque rôle, refus journalisés |
| Document piégé | Type réel vérifié (PDF, JPEG, PNG), 5 Mo maximum, nom aléatoire sur le disque, téléchargement forcé |
| Perte du serveur | Sauvegardes chiffrées quotidiennes, à copier hors du serveur |
| Contestation d'une action | Journal d'audit non modifiable, avec l'adresse IP réelle de chaque action |
| Exposition des services internes | Seul Nginx est joignable ; la base et l'API restent sur le réseau Docker interne |
