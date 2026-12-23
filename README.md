# EduSecure

Plateforme web sécurisée de gestion d'établissements scolaires et universitaires.

## Objectif

Centraliser la gestion administrative et pédagogique : élèves, enseignants, classes,
inscriptions, notes, absences, emplois du temps, documents et journal d'audit,
avec une attention particulière à la sécurité et à la protection des données.

## Première version (MVP)

- Authentification et gestion des rôles
- Élèves, enseignants et classes
- Inscriptions
- Notes et absences
- Journal d'audit
- Sauvegardes et sécurité de base

## Pile technique envisagée

- Frontend : Next.js / React
- Backend : Django / Django REST Framework
- Base de données : PostgreSQL
- Déploiement : Docker, Nginx, stockage S3

## Ce qui fonctionne aujourd'hui

- Connexion par identifiant et mot de passe (Argon2id, jetons JWT courts, révocation à la déconnexion,
  limitation des tentatives).
- Cinq rôles : administrateur, direction, enseignant, élève, parent.
- Années scolaires, classes, enseignants et élèves, avec des droits par rôle :
  la direction voit tout, un enseignant ne voit que ses classes, un parent ses enfants, un élève sa fiche.
- Journal d'audit non modifiable : connexions, échecs de connexion, créations, modifications, désactivations.
- Inscriptions par année scolaire : valider une inscription place l'élève dans sa classe.
- Matières, évaluations (coefficient, barème, trimestre) et notes. Un enseignant ne note que ses classes.
- Absences et retards : saisis par l'enseignant, justifiés par la direction.
- Bulletin par trimestre : moyennes par matière ramenées sur 20 et pondérées, moyenne générale, absences.
- Emploi du temps par classe et par enseignant, avec refus des conflits (classe, enseignant ou salle
  déjà occupés).
- Documents des élèves (PDF, JPEG, PNG, 5 Mo au plus) : type réel vérifié, nom aléatoire sur le disque,
  aucun accès public, téléchargement seulement via l'API avec contrôle des droits et journalisation.
  Les parents peuvent déposer un justificatif pour leur enfant.
- Formations : départements, formations (cycle, durée, responsable), classes rattachées, matières avec crédits.
- Administration dans l'interface : comptes (création, désactivation, mot de passe), fiches enseignants et
  affectations, années, départements, formations, classes et matières.
- Notifications automatiques à l'élève et à ses parents : nouvelle note, absence ou retard, justification,
  document déposé, inscription. Compteur de non-lues dans le menu, « tout marquer comme lu ».
- Annonces : la direction écrit à tout l'établissement, au personnel, aux enseignants, aux familles ou à une
  classe ; un enseignant écrit seulement à ses classes. Chaque annonce notifie ses destinataires.
- Tableau de bord selon le rôle : indicateurs et alertes de sécurité pour la direction, cours du jour et
  notes à compléter pour l'enseignant, prochain cours, dernières notes et absences pour chaque enfant.
- Sécurité des comptes : connexion par identifiant, e-mail ou matricule ; verrouillage 15 minutes après
  5 échecs (déverrouillage possible par la direction) ; double authentification par application (TOTP,
  secret chiffré en base, code à usage unique) ; mot de passe oublié par lien e-mail valable 1 heure ;
  « déconnecter tous les appareils » avec révocation immédiate des jetons ; historique des connexions ;
  alerte en cas de connexion depuis une nouvelle adresse ; déconnexion après 15 minutes d'inactivité.
- Sauvegardes chiffrées de la base et des documents (commande, interface administrateur, tâche
  quotidienne dans Docker), vérification sans rien modifier et restauration en ligne de commande.
- Interface web : connexion, tableau de bord, élèves et bulletins, classes, notes, absences, journal d'audit.
- Saisie dans l'interface : la direction ajoute des élèves et justifie les absences ; un enseignant crée
  ses évaluations, remplit la feuille de notes de la classe et signale les absences et retards.
- Cours en ligne (comme Moodle ou Chamilo) : un espace par classe et par matière, découpé en chapitres, avec des
  supports à télécharger (PDF, images, Word, Excel, PowerPoint, OpenDocument, MP3, MP4 ; 50 Mo au plus, type
  vérifié), des liens et des pages de texte. L'enseignant publie, masque et réordonne ; les élèves sont prévenus
  des nouveaux contenus, cochent ce qu'ils ont terminé et voient leur progression ; l'enseignant suit
  l'avancement de chaque élève.
- Devoirs à rendre : consigne, date limite (rendus en retard acceptés ou non), barème. L'élève rend un texte et/ou
  un fichier et peut le remplacer jusqu'à la correction ; l'enseignant voit toutes les copies, note et commente.
  Si le devoir compte dans les notes, la note est reportée automatiquement dans le carnet de notes et le bulletin.
- Quiz : questions à choix unique, à choix multiples (points partiels), vrai/faux et réponse courte (majuscules,
  accents et espaces ignorés). Dates d'ouverture et de fermeture, durée limitée avec envoi automatique, nombre de
  tentatives, ordre des questions mélangé, réponses enregistrées au fil de l'eau. Correction automatique ; la
  meilleure tentative peut compter dans les notes. Les questions sont verrouillées dès la première tentative.
- Forum de chaque cours : discussions et réponses, notifications aux participants ; l'enseignant épingle, ferme
  ou supprime. Les parents lisent sans écrire.
- Messagerie privée : conversations à plusieurs, non lus dans le menu, archivage. Les enseignants écrivent aux
  élèves et parents de leurs classes ; élèves et parents écrivent à leurs enseignants et à la direction (pas
  d'échanges entre élèves). Personne, direction comprise, ne lit une conversation dont il ne fait pas partie, et
  le journal ne garde jamais le contenu des messages. Envoi limité à 30 messages par minute
  (`MESSAGE_THROTTLE_RATE`).
- Carnet de notes du cours (enseignants et direction) : tous les devoirs et quiz par élève, moyenne sur 20,
  progression, export CSV pour Excel (séparateur « ; », export inscrit au journal, formules neutralisées).
- Calendrier : devoirs à rendre, ouvertures et fins de quiz, évaluations des classes, avec « fait » / « à faire »
  pour l'élève et ses parents ; vue mois sur ordinateur, liste des jours chargés sur mobile.
- Badges et certificats : par cours, attribués automatiquement (cours terminé, moyenne atteinte) ou à la main ;
  notification à l'élève et à ses parents, page « Mes badges ». Un badge peut donner un certificat imprimable
  (PDF via le navigateur) avec un QR code qui renvoie vers une page publique de vérification (`/verifier/<code>`,
  prénom et initiale seulement). Le nom de l'établissement vient de `SCHOOL_NAME`.
- Import et export de cours : archive .zip (manifest.json + fichiers) avec chapitres, ressources, devoirs, quiz et
  badges, sans aucune donnée d'élève. Import tout-ou-rien, fichiers revérifiés, liens http(s) seulement, taille
  plafonnée (`COURSE_IMPORT_MAX_SIZE_MB`, 50 par défaut) ; devoirs et quiz importés masqués. Copie directe d'un
  cours vers un autre (autre classe du même niveau).
- Classes virtuelles : séances planifiées par cours avec un lien de visioconférence (salle Jitsi Meet créée
  automatiquement, ou lien BigBlueButton, Teams, Zoom, Meet… en https). Élèves et parents prévenus, séances dans le
  calendrier. Les élèves rejoignent de 15 minutes avant le début jusqu'à la fin ; chaque connexion est notée
  (présences visibles par l'enseignant) et le lien n'est donné qu'à ce moment. Lien d'enregistrement facultatif.

## Lancer le projet en local

Avec Docker :

```bash
docker compose up --build
docker compose exec backend python manage.py seed_demo   # données de démonstration
```

Puis ouvrir http://localhost:3000. Les comptes de démonstration sont `admin`, `direction`, `prof`,
`parent` et `eleve`, avec le mot de passe `Demo-EduSecure-2026`.

Sans Docker :

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=true
python manage.py migrate && python manage.py seed_demo
python manage.py runserver

cd ../frontend
npm install
npm run dev
```

Sous Windows, évitez de placer le projet dans un dossier synchronisé par OneDrive : la création de
l'environnement Python peut y échouer et le serveur de développement peut s'arrêter. Si besoin, lancez
`python manage.py runserver --noreload`.

## Réglages de sécurité (variables d'environnement)

| Variable | Rôle | Par défaut |
| --- | --- | --- |
| `LOCKOUT_THRESHOLD` / `LOCKOUT_MINUTES` | Échecs avant verrouillage, durée du verrouillage | 5 / 15 |
| `LOGIN_THROTTLE_RATE` | Tentatives de connexion par adresse IP | 10/min |
| `FIELD_ENCRYPTION_KEY` | Clé Fernet des secrets 2FA. À définir en production : sans elle, la clé dérive de `DJANGO_SECRET_KEY`, et changer cette dernière oblige chacun à réactiver la 2FA. Générer avec `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` | dérivée |
| `FRONTEND_URL` | Adresse du site dans les e-mails de réinitialisation | http://localhost:3000 |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Envoi des e-mails (SMTP). En développement, les e-mails s'affichent dans la console du backend. | console |
| `BACKUP_ENCRYPTION_KEY`, `BACKUP_DIR`, `BACKUP_KEEP` | Sauvegardes (voir ci-dessous) | obligatoire hors développement / `backend/var/backups` / 14 |
| `DJANGO_TIME_ZONE` | Fuseau horaire (noms des sauvegardes, dates côté serveur), par exemple `Europe/Paris` | UTC |
| `DOCUMENT_MAX_SIZE_MB` / `COURSE_FILE_MAX_SIZE_MB` | Taille maximale des documents d'élèves / des supports de cours | 5 / 50 |
| `SCHOOL_NAME`, `SCHOOL_ADDRESS`, `SCHOOL_CITY`, `SCHOOL_HEAD_NAME`, `SCHOOL_HEAD_TITLE` | Mentions imprimées sur les certificats (nom, adresse, ville, signataire et sa fonction) | EduSecure / vide / vide / vide / Le chef d'établissement |
| `PAYMENT_CURRENCY` | Devise des frais scolaires (code ISO 4217) | XOF (franc CFA) |
| `PAYMENT_PROVIDER` | Prestataire de paiement en ligne. Seul `test` (paiement simulé) existe pour l'instant ; vide = paiement en ligne désactivé | `test` en mode DEBUG, sinon vide |
| `PAYMENT_ALLOW_TEST` | Autorise le paiement simulé hors mode DEBUG (démonstration uniquement) | 0 |
| `ANTHROPIC_API_KEY` | Clé de l'API Claude pour l'assistant conversationnel ; vide = assistant masqué | vide |
| `ASSISTANT_MODEL`, `ASSISTANT_EFFORT` | Modèle Claude et niveau d'effort de l'assistant | claude-opus-5-6 / low |
| `IDLE_LOGOUT_MINUTES` (frontend) | Déconnexion après inactivité | 15 |

Les comptes de démonstration ont une adresse fictive `<identifiant>@demo.edusecure.test` pour essayer « mot de passe oublié ».

## Assistant conversationnel

Le bouton « Assistant » en bas à droite répond aux questions sur la plateforme (où trouver une information,
comment faire une démarche) avec l'API Claude d'Anthropic. Pour l'activer, créez une clé sur
https://platform.claude.com (Settings > API keys), puis définissez la variable d'environnement
`ANTHROPIC_API_KEY` avant de lancer le backend et redémarrez-le :

- sous Windows, dans PowerShell : `setx ANTHROPIC_API_KEY "sk-ant-..."` (puis ouvrez un nouveau terminal) ;
- en production : ajoutez `ANTHROPIC_API_KEY=sk-ant-...` à `deploy/.env` (voir docs/DEPLOIEMENT.md).

- L'assistant ne voit que les données que l'utilisateur voit déjà sur son tableau de bord (et ses factures pour
  une famille) ; il ne peut rien modifier.
- Les questions et ces données sont envoyées à Anthropic pour produire la réponse ; les conversations ne sont pas
  enregistrées dans EduSecure. Informez-en les familles (politique de confidentialité).
- 20 questions par minute et par utilisateur au maximum. Chaque question est facturée par Anthropic selon le modèle
  choisi (`ASSISTANT_MODEL`).

## Mise en production

Le guide pas à pas est dans [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md) : serveur Linux, Docker, Nginx en HTTPS
(`docker-compose.prod.yml`, `deploy/nginx.conf`, `deploy/.env.example`), premier administrateur, sauvegardes hors
serveur, mises à jour et surveillance.

## Sauvegardes

Une sauvegarde est un fichier `edusecure-AAAAMMJJ-HHMMSS.esbk` : la base au format JSON de Django et les documents
déposés, compressés puis chiffrés par blocs (Fernet : AES-128 et signature HMAC). Un fichier modifié, tronqué ou ouvert
avec une autre clé est refusé.

1. Générer une clé une fois et la ranger hors du serveur (gestionnaire de mots de passe, coffre) :
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
   puis la donner au backend dans `BACKUP_ENCRYPTION_KEY`. Sans cette clé, les sauvegardes sont perdues.
2. Créer une sauvegarde : `python manage.py backup_create` ou Administration > Sauvegardes (administrateurs).
   Dossier : `BACKUP_DIR` (par défaut `backend/var/backups`). Les `BACKUP_KEEP` plus récentes sont gardées (14).
3. Vérifier une sauvegarde sans rien toucher : `python manage.py backup_verify <fichier>`.
4. Restaurer (remplace toutes les données, sauvegarde l'état actuel avant) :
   `python manage.py backup_restore <fichier>` puis taper `RESTAURER`.

Planification : avec Docker, le service `backup` en fait une par jour. Sous Windows, une tâche planifiée qui lance
`C:\chemin\venv\Scripts\python.exe manage.py backup_create` dans le dossier `backend` ; sous Linux, une ligne cron.
Copiez régulièrement le dossier des sauvegardes sur un autre support (disque externe, stockage S3) : une sauvegarde
restée sur le même serveur ne protège pas d'une panne de ce serveur.

## Organisation du code

- `backend/` : API Django REST (`accounts` pour les comptes et rôles, `school` pour la scolarité et les inscriptions,
  `academics` pour les notes et absences, `timetable` pour l'emploi du temps, `documents` pour les fichiers, `courses` pour les cours en ligne,
  `audit` pour le journal).
- `frontend/` : interface Next.js. Les jetons sont gardés dans des cookies `httpOnly`,
  jamais accessibles au JavaScript du navigateur.
- Tests : `cd backend && python manage.py test`.
