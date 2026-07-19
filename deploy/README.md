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

## Bibliothèque d'instruments (M4)

La migration `0004` crée l'extension **pgvector** (l'image `pgvector/pgvector:
pg16` du compose l'embarque). Après le premier démarrage :

```sh
# 1. Soundfont d'amorçage (MIT) dans l'image worker/api :
apt-get install -y fluid-soundfont-gm       # /usr/share/sounds/sf2/FluidR3_GM.sf2

# 2. Corpus + index (≈ 20-40 min, relançable — ne refait pas le déjà-indexé) :
docker compose exec api python -m app.bootstrap_instruments --index

# 3. Vérification :
curl -fsS -b cookie.txt https://$ORPHEE_DOMAIN/api/v1/instruments | head -c 300
```

Bibliothèques supplémentaires (Salamander, VSCO-2 CE…) : télécharger via
`modules/instruments/scripts/fetch_corpus.py` puis importer par
`POST /api/v1/instruments/import` (licence obligatoire, stockée par
instrument — SPEC §12).

## Check-list de mise en production (test de sortie M4 / Module 1)

- [ ] DNS : A/AAAA de `ORPHEE_DOMAIN` → serveur ; `curl -I https://…` répond.
- [ ] TLS : certificat Caddy émis (journal `docker compose logs caddy`).
- [ ] Migrations : `docker compose logs api-migrate` se termine sur `0004`.
- [ ] Sauvegardes : cron `pg_dump` + `rsync` des blobs actifs (section ci-dessus),
      restauration testée une fois (`psql < dump` + rsync inverse).
- [ ] `/metrics` scrapé depuis le réseau interne uniquement.
- [ ] Corpus d'instruments amorcé et indexé (`app.bootstrap_instruments --index`).
- [ ] Parcours complet : upload mp3 → stems audibles → partition (4 formats) →
      grille d'accords corrigeable → top-10 d'instruments justifié par piste.

## Note M0

À ce jalon, la pile sert : la page de connexion (UI), `/health`, `/metrics` et
l'auth. Le service `worker` est derrière le profil compose `m1` et s'activera
au jalon M1 (`docker compose --profile m1 up -d`).
