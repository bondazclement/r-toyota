# Déploiement Orphée — UpCloud, Ubuntu 24.04 (SPEC §10)

Dimensionnement minimal recommandé : **8 vCPU / 16 Go RAM / 160 Go SSD**
(Demucs sur CPU est le goulot d'étranglement à partir de M1).

## Installation initiale

```sh
# 1. Docker + compose
apt-get update && apt-get install -y docker.io docker-compose-v2 git

# 2. Récupérer le dépôt
git clone <repo> /opt/orphee && cd /opt/orphee/deploy

# 3. Configuration — AUCUN secret dans Git
cp ../.env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # → ORPHEE_SECRET_KEY
$EDITOR .env    # domaine, mots de passe, utilisateur initial

# 4. DNS : faire pointer ORPHEE_DOMAIN (A/AAAA) vers le serveur
#    → Caddy obtient le certificat TLS automatiquement au premier accès.

# 5. Démarrage supervisé
cp systemd/orphee.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now orphee
```

Les migrations Alembic sont exécutées par le job d'init `api-migrate` avant le
démarrage de l'API à chaque `up`.

## Vérifications

```sh
curl -fsS https://$ORPHEE_DOMAIN/health        # {"status":"ok",...}
curl -fsS https://$ORPHEE_DOMAIN/api/v1/openapi.json | head -c 200
docker compose ps                               # tous les services healthy
docker compose logs api | tail                  # journaux JSON structurés
```

`/metrics` (Prometheus) est exposé par le conteneur api ; ne pas le publier via
Caddy sans authentification — le scraper depuis le réseau interne compose.

## Sauvegardes (SPEC §10)

```sh
# pg_dump quotidien (cron) :
docker compose exec -T db pg_dump -U orphee orphee | gzip > /backup/orphee-$(date +%F).sql.gz
# blobs (volume docker → rsync) :
rsync -a /var/lib/docker/volumes/orphee_blobs/_data/ backup-host:/backup/blobs/
```

## Mise à jour

```sh
cd /opt/orphee && git pull
cd deploy && docker compose build && systemctl reload orphee
```

## Note M0

À ce jalon, la pile sert : la page de connexion (UI), `/health`, `/metrics` et
l'auth. Le service `worker` est derrière le profil compose `m1` et s'activera
au jalon M1 (`docker compose --profile m1 up -d`).
