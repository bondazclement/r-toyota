#!/usr/bin/env bash
# Installateur tout-en-un d'Orphée pour un poste Fedora (43 et voisines).
#
#   bash install/orphee-install.sh                 # installation complète
#   bash install/orphee-install.sh --help          # options
#
# Ce script est IDEMPOTENT : le relancer répare/complète une installation
# existante sans rien détruire. Il n'installe rien hors des paquets système
# (dnf), de ~/.local et de la base PostgreSQL locale.
set -Eeuo pipefail

# ---------------------------------------------------------------------------
# Constantes et valeurs par défaut
# ---------------------------------------------------------------------------

readonly ORPHEE_VERSION="0.1.0"
readonly DEFAULT_PORT=7666
readonly DEFAULT_DB_NAME="orphee"
readonly DEFAULT_DB_USER="orphee"
readonly PGVECTOR_VERSION="v0.8.0"

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
REPO_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
readonly SCRIPT_DIR REPO_DIR

CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/orphee"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/orphee"
BIN_DIR="$HOME/.local/bin"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ENV_FILE="$CONFIG_DIR/orphee.env"

PORT=$DEFAULT_PORT
DB_MODE=native          # native | podman
GPU_MODE=auto           # auto | cuda | cpu
SEPARATOR=auto          # auto | demucs | bandsplit
INSTRUMENTS=curated     # curated | all | none
ASSUME_YES=0
DRY_RUN=0
SKIP_OS_CHECK=0
INSTALL_SERVICE=1
ENABLE_LINGER=1
USER_EMAIL=""
USER_PASSWORD=""

# ---------------------------------------------------------------------------
# Journalisation
# ---------------------------------------------------------------------------

if [[ -t 1 ]]; then
    C_RESET=$'\033[0m'; C_BOLD=$'\033[1m'; C_DIM=$'\033[2m'
    C_GOLD=$'\033[38;5;179m'; C_GREEN=$'\033[38;5;107m'
    C_RED=$'\033[38;5;167m'; C_BLUE=$'\033[38;5;110m'
else
    C_RESET=""; C_BOLD=""; C_DIM=""; C_GOLD=""; C_GREEN=""; C_RED=""; C_BLUE=""
fi
readonly C_RESET C_BOLD C_DIM C_GOLD C_GREEN C_RED C_BLUE

STEP_INDEX=0
STEP_TOTAL=14

log()      { printf '%s\n' "$*"; }
info()     { printf '   %s%s%s\n' "$C_DIM" "$*" "$C_RESET"; }
ok()       { printf '   %s✓%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn()     { printf '   %s!%s %s\n' "$C_GOLD" "$C_RESET" "$*" >&2; }
err()      { printf '%s✗ %s%s\n' "$C_RED" "$*" "$C_RESET" >&2; }

step() {
    STEP_INDEX=$((STEP_INDEX + 1))
    printf '\n%s[%d/%d]%s %s%s%s\n' \
        "$C_BLUE" "$STEP_INDEX" "$STEP_TOTAL" "$C_RESET" "$C_BOLD" "$*" "$C_RESET"
}

die() {
    err "$*"
    printf '\n%sL'\''installation s'\''est arrêtée. Rien n'\''a été laissé en marche.%s\n' \
        "$C_DIM" "$C_RESET" >&2
    printf '%sRelancer le script reprend là où il s'\''est arrêté.%s\n' "$C_DIM" "$C_RESET" >&2
    exit 1
}

on_error() {
    local line=$1
    err "échec ligne $line (voir le message ci-dessus)"
    exit 1
}
trap 'on_error $LINENO' ERR

# Exécute une commande (ou l'affiche en --dry-run).
run() {
    if (( DRY_RUN )); then
        printf '   %s$ %s%s\n' "$C_DIM" "$*" "$C_RESET"
        return 0
    fi
    "$@"
}

# Idem, mais tolère l'échec (renvoie le code).
run_soft() {
    if (( DRY_RUN )); then
        printf '   %s$ %s%s\n' "$C_DIM" "$*" "$C_RESET"
        return 0
    fi
    "$@" || return $?
}

banner() {
    printf '%s\n' "$C_GOLD"
    cat <<'LYRE'
      ___
     /   \    ORPHÉE
    | ) ( |   transcription · instruments · moteur de son
    |_/ \_|
LYRE
    printf '%s' "$C_RESET"
    printf '%sInstallation locale — poste Fedora, interface web sur localhost%s\n' \
        "$C_DIM" "$C_RESET"
}

usage() {
    cat <<USAGE
Installateur Orphée $ORPHEE_VERSION (poste local Fedora)

Usage : bash install/orphee-install.sh [options]

Options :
  --port N              port de l'interface web locale (défaut : $DEFAULT_PORT)
  --email ADRESSE       identifiant de connexion (défaut : demandé)
  --password MOT        mot de passe (défaut : demandé, ou généré avec --yes)
  --db native|podman    PostgreSQL du système (défaut) ou conteneur podman
  --gpu auto|cuda|cpu   accélération de la séparation (défaut : auto)
  --separator auto|demucs|bandsplit
                        moteur de séparation (défaut : auto selon le matériel)
  --instruments curated|all|none
                        bibliothèque indexée à l'installation (défaut : curated)
  --no-service          n'installe pas le service systemd utilisateur
  --no-linger           n'active pas le démarrage automatique à l'allumage
  --skip-os-check       autorise une distribution dérivée (Nobara, RHEL…)
  --yes, -y             ne pose aucune question (valeurs par défaut)
  --dry-run             affiche les commandes sans rien exécuter
  --help, -h            cette aide

Exemples :
  bash install/orphee-install.sh --yes
  bash install/orphee-install.sh --port 8080 --instruments all
  bash install/orphee-install.sh --gpu cpu --separator bandsplit
USAGE
}

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------

parse_args() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --port)         PORT=${2:?}; shift 2 ;;
            --email)        USER_EMAIL=${2:?}; shift 2 ;;
            --password)     USER_PASSWORD=${2:?}; shift 2 ;;
            --db)           DB_MODE=${2:?}; shift 2 ;;
            --gpu)          GPU_MODE=${2:?}; shift 2 ;;
            --separator)    SEPARATOR=${2:?}; shift 2 ;;
            --instruments)  INSTRUMENTS=${2:?}; shift 2 ;;
            --no-service)   INSTALL_SERVICE=0; shift ;;
            --no-linger)    ENABLE_LINGER=0; shift ;;
            --skip-os-check) SKIP_OS_CHECK=1; shift ;;
            -y|--yes)       ASSUME_YES=1; shift ;;
            --dry-run)      DRY_RUN=1; shift ;;
            -h|--help)      usage; exit 0 ;;
            *)              usage >&2; die "option inconnue : $1" ;;
        esac
    done

    [[ "$PORT" =~ ^[0-9]+$ ]] && (( PORT > 1023 && PORT < 65536 )) \
        || die "--port doit être un entier entre 1024 et 65535 (reçu : $PORT)"
    case "$DB_MODE" in native|podman) ;; *) die "--db : native ou podman" ;; esac
    case "$GPU_MODE" in auto|cuda|cpu) ;; *) die "--gpu : auto, cuda ou cpu" ;; esac
    case "$SEPARATOR" in auto|demucs|bandsplit) ;; *)
        die "--separator : auto, demucs ou bandsplit" ;; esac
    case "$INSTRUMENTS" in curated|all|none) ;; *)
        die "--instruments : curated, all ou none" ;; esac

    (( INSTALL_SERVICE )) || STEP_TOTAL=$((STEP_TOTAL - 1))
}

ask() {
    # ask "question" "défaut" → réponse sur stdout
    local question=$1 default=${2:-} answer=""
    if (( ASSUME_YES )) || [[ ! -t 0 ]]; then
        printf '%s' "$default"
        return 0
    fi
    read -r -p "   $question${default:+ [$default]} : " answer </dev/tty || true
    printf '%s' "${answer:-$default}"
}

ask_secret() {
    local question=$1 answer=""
    if (( ASSUME_YES )) || [[ ! -t 0 ]]; then
        return 0
    fi
    read -r -s -p "   $question : " answer </dev/tty || true
    printf '\n' >&2
    printf '%s' "$answer"
}

# ---------------------------------------------------------------------------
# 1. Vérifications préalables
# ---------------------------------------------------------------------------

check_system() {
    step "Vérification du poste"

    [[ $EUID -ne 0 ]] || die "à lancer en utilisateur normal (le script appelle sudo lui-même)"

    if [[ -r /etc/os-release ]]; then
        # shellcheck disable=SC1091
        . /etc/os-release
        info "distribution : ${PRETTY_NAME:-inconnue}"
        if [[ "${ID:-}" != "fedora" ]] && [[ "${ID_LIKE:-}" != *fedora* ]]; then
            if (( SKIP_OS_CHECK )); then
                warn "distribution non Fedora — poursuite forcée (--skip-os-check)"
            else
                die "ce script cible Fedora (ou dérivée). Forcer avec --skip-os-check."
            fi
        fi
        if [[ -n "${VERSION_ID:-}" ]] && (( ${VERSION_ID%%.*} < 40 )) 2>/dev/null; then
            warn "Fedora ${VERSION_ID} est ancienne ; testé sur 41+"
        fi
    else
        (( SKIP_OS_CHECK )) || die "/etc/os-release illisible : impossible d'identifier la distribution"
    fi

    if command -v rpm-ostree >/dev/null 2>&1 && [[ -d /sysroot/ostree ]]; then
        die "système immuable détecté (Silverblue/Bazzite/Kinoite).
   Installez Orphée dans un conteneur : toolbox create orphee && toolbox enter orphee,
   puis relancez ce script à l'intérieur (voir docs/GUIDE-FEDORA.md, §Annexes)."
    fi

    command -v dnf >/dev/null 2>&1 || die "dnf introuvable : distribution non supportée"
    command -v sudo >/dev/null 2>&1 || die "sudo est requis pour installer les paquets système"
    command -v systemctl >/dev/null 2>&1 || die "systemd est requis"

    local cores mem_gb free_gb
    cores=$(nproc)
    mem_gb=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo)
    free_gb=$(df -BG --output=avail "$HOME" | tail -1 | tr -dc '0-9')
    info "processeur : ${cores} cœurs · mémoire : ${mem_gb} Go · libre dans \$HOME : ${free_gb} Go"

    (( mem_gb >= 8 )) || warn "moins de 8 Go de RAM : la séparation Demucs risque d'échouer"
    (( free_gb >= 15 )) || warn "moins de 15 Go libres : prévoir de la place (modèles + audio)"

    if ! curl -fsS --max-time 10 -o /dev/null https://pypi.org 2>/dev/null; then
        warn "accès réseau à PyPI incertain : l'installation a besoin d'Internet"
    fi

    if ss -ltn 2>/dev/null | grep -q ":$PORT "; then
        die "le port $PORT est déjà utilisé. Choisissez-en un autre avec --port."
    fi

    ok "poste compatible"
}

detect_hardware() {
    step "Détection du matériel audio/GPU"

    local has_nvidia=0
    if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
        has_nvidia=1
        info "GPU NVIDIA : $(nvidia-smi -L | head -1 | cut -d'(' -f1)"
    elif [[ -d /sys/module/amdgpu ]]; then
        info "GPU AMD détecté (ROCm non configuré automatiquement)"
    else
        info "pas de GPU exploitable détecté"
    fi

    if [[ "$GPU_MODE" == auto ]]; then
        (( has_nvidia )) && GPU_MODE=cuda || GPU_MODE=cpu
    fi
    if [[ "$GPU_MODE" == cuda ]] && (( ! has_nvidia )); then
        warn "--gpu cuda demandé sans GPU NVIDIA visible : PyTorch tombera sur le processeur"
    fi

    if [[ "$SEPARATOR" == auto ]]; then
        local cores; cores=$(nproc)
        if [[ "$GPU_MODE" == cuda ]] || (( cores >= 8 )); then
            SEPARATOR=demucs
        else
            SEPARATOR=bandsplit
        fi
    fi

    ok "séparation : $SEPARATOR ($( [[ "$GPU_MODE" == cuda ]] && echo "GPU CUDA" || echo "processeur" ))"
    [[ "$SEPARATOR" == demucs ]] && info "PyTorch + modèles Demucs : ~3 Go à télécharger"
}

# ---------------------------------------------------------------------------
# 2. Paquets système
# ---------------------------------------------------------------------------

dnf_install() {
    (( $# )) || return 0
    run sudo dnf install -y --setopt=install_weak_deps=False "$@"
}

rpm_installed() { rpm -q "$1" >/dev/null 2>&1; }

install_system_packages() {
    step "Paquets système (dnf)"

    local base=(git cmake gcc gcc-c++ make pkgconf-pkg-config
                nodejs npm
                fluidsynth fluid-soundfont-gm
                libsndfile
                curl tar xz)
    local missing=()
    local package
    for package in "${base[@]}"; do
        rpm_installed "$package" || missing+=("$package")
    done

    if (( ${#missing[@]} )); then
        info "à installer : ${missing[*]}"
        dnf_install "${missing[@]}"
    fi
    ok "outils de base présents"

    install_ffmpeg
}

install_ffmpeg() {
    # Fedora livre `ffmpeg-free`, amputé de décodeurs (selon la version).
    # RPM Fusion fournit le ffmpeg complet — indispensable pour lire des mp3,
    # m4a et autres formats d'origine (SPEC §4.2 : compatibilité large).
    if command -v ffmpeg >/dev/null 2>&1 && ffmpeg_has_mp3; then
        ok "ffmpeg complet déjà présent"
        return 0
    fi

    local fedora_release
    fedora_release=$(rpm -E %fedora 2>/dev/null || echo 43)
    if ! rpm_installed rpmfusion-free-release; then
        info "activation du dépôt RPM Fusion (libre) pour ffmpeg complet"
        run_soft sudo dnf install -y \
            "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-${fedora_release}.noarch.rpm" \
            || warn "RPM Fusion indisponible : on garde le ffmpeg de Fedora"
    fi

    if rpm_installed ffmpeg-free; then
        run_soft sudo dnf swap -y ffmpeg-free ffmpeg --allowerasing \
            || warn "remplacement de ffmpeg-free impossible : certains formats resteront illisibles"
    else
        dnf_install ffmpeg || dnf_install ffmpeg-free
    fi

    if (( ! DRY_RUN )); then
        command -v ffmpeg >/dev/null 2>&1 || die "ffmpeg absent après installation"
        ffmpeg_has_mp3 || warn "ffmpeg installé mais sans décodeur mp3 : voir le guide (§Dépannage)"
    fi
    ok "ffmpeg opérationnel"
}

ffmpeg_has_mp3() {
    ffmpeg -hide_banner -decoders 2>/dev/null | grep -qE '^ *A[^ ]* +mp3 '
}

# ---------------------------------------------------------------------------
# 3. PostgreSQL + pgvector
# ---------------------------------------------------------------------------

setup_database() {
    step "Base de données PostgreSQL + pgvector"
    if [[ "$DB_MODE" == podman ]]; then
        setup_database_podman
    else
        setup_database_native
    fi
}

setup_database_native() {
    rpm_installed postgresql-server || dnf_install postgresql-server postgresql-contrib
    install_pgvector

    if (( ! DRY_RUN )) && [[ ! -f /var/lib/pgsql/data/PG_VERSION ]]; then
        info "initialisation du cluster PostgreSQL"
        run sudo postgresql-setup --initdb
    fi
    run sudo systemctl enable --now postgresql
    (( DRY_RUN )) || sleep 2

    configure_pg_hba
    create_database_role
}

install_pgvector() {
    if rpm_installed pgvector || (( DRY_RUN )); then
        ok "pgvector présent"
        return 0
    fi
    if sudo dnf install -y pgvector >/dev/null 2>&1; then
        ok "pgvector installé depuis les dépôts Fedora"
        return 0
    fi
    warn "paquet pgvector absent des dépôts : compilation depuis les sources"
    dnf_install postgresql-server-devel
    local build; build=$(mktemp -d)
    run git clone --depth 1 --branch "$PGVECTOR_VERSION" \
        https://github.com/pgvector/pgvector.git "$build/pgvector"
    run make -C "$build/pgvector"
    run sudo make -C "$build/pgvector" install
    rm -rf "$build"
    ok "pgvector compilé et installé ($PGVECTOR_VERSION)"
}

configure_pg_hba() {
    # Fedora authentifie les connexions TCP locales par `ident` : l'API se
    # connecte par mot de passe (asyncpg), il faut donc une règle scram pour
    # notre rôle. On l'insère AVANT les règles par défaut, avec un marqueur
    # pour rester idempotent.
    local hba=/var/lib/pgsql/data/pg_hba.conf
    local marker="# orphee (installateur local)"
    if (( DRY_RUN )); then
        info "règle pg_hba pour $DEFAULT_DB_USER (scram-sha-256 sur 127.0.0.1)"
        return 0
    fi
    [[ -f "$hba" ]] || die "pg_hba.conf introuvable ($hba) : cluster PostgreSQL non initialisé"
    if sudo grep -qF "$marker" "$hba"; then
        ok "pg_hba.conf déjà configuré"
        return 0
    fi
    sudo cp -a "$hba" "$hba.orphee.bak"
    sudo tee "$hba.new" >/dev/null <<HBA
$marker
host    $DEFAULT_DB_NAME    $DEFAULT_DB_USER    127.0.0.1/32    scram-sha-256
host    $DEFAULT_DB_NAME    $DEFAULT_DB_USER    ::1/128         scram-sha-256
$(sudo cat "$hba")
HBA
    sudo mv "$hba.new" "$hba"
    sudo chown postgres:postgres "$hba"
    sudo chmod 600 "$hba"
    sudo systemctl reload postgresql
    ok "pg_hba.conf : accès local par mot de passe pour « $DEFAULT_DB_USER » (sauvegarde .bak)"
}

psql_admin() {
    sudo -u postgres psql -v ON_ERROR_STOP=1 -tAc "$1"
}

create_database_role() {
    if (( DRY_RUN )); then
        info "création du rôle et de la base « $DEFAULT_DB_NAME » + extension vector"
        return 0
    fi
    local password
    password=$(load_or_create_db_password)

    if [[ $(psql_admin "SELECT 1 FROM pg_roles WHERE rolname='$DEFAULT_DB_USER'") != "1" ]]; then
        psql_admin "CREATE ROLE $DEFAULT_DB_USER LOGIN PASSWORD '$password'" >/dev/null
        ok "rôle PostgreSQL « $DEFAULT_DB_USER » créé"
    else
        psql_admin "ALTER ROLE $DEFAULT_DB_USER LOGIN PASSWORD '$password'" >/dev/null
        ok "rôle PostgreSQL « $DEFAULT_DB_USER » mis à jour"
    fi

    if [[ $(psql_admin "SELECT 1 FROM pg_database WHERE datname='$DEFAULT_DB_NAME'") != "1" ]]; then
        psql_admin "CREATE DATABASE $DEFAULT_DB_NAME OWNER $DEFAULT_DB_USER" >/dev/null
        ok "base « $DEFAULT_DB_NAME » créée"
    fi
    sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$DEFAULT_DB_NAME" \
        -c "CREATE EXTENSION IF NOT EXISTS vector" >/dev/null \
        || die "extension pgvector indisponible : voir le guide (§Dépannage, pgvector)"
    ok "extension pgvector active dans « $DEFAULT_DB_NAME »"
}

setup_database_podman() {
    rpm_installed podman || dnf_install podman
    local password; password=$(load_or_create_db_password)
    if (( DRY_RUN )); then
        info "conteneur podman pgvector/pgvector:pg16 sur 127.0.0.1:5432"
        return 0
    fi
    if podman container exists orphee-postgres; then
        podman start orphee-postgres >/dev/null 2>&1 || true
    else
        podman run -d --name orphee-postgres \
            -e POSTGRES_USER="$DEFAULT_DB_USER" \
            -e POSTGRES_PASSWORD="$password" \
            -e POSTGRES_DB="$DEFAULT_DB_NAME" \
            -p 127.0.0.1:5432:5432 \
            -v orphee-pgdata:/var/lib/postgresql/data \
            docker.io/pgvector/pgvector:pg16 >/dev/null
    fi
    local attempt
    for attempt in $(seq 1 30); do
        podman exec orphee-postgres pg_isready -U "$DEFAULT_DB_USER" >/dev/null 2>&1 && break
        sleep 1
    done
    podman exec orphee-postgres psql -U "$DEFAULT_DB_USER" -d "$DEFAULT_DB_NAME" \
        -c "CREATE EXTENSION IF NOT EXISTS vector" >/dev/null
    ok "PostgreSQL (podman) prêt sur 127.0.0.1:5432"
}

load_or_create_db_password() {
    local secrets="$CONFIG_DIR/db-password"
    if [[ -f "$secrets" ]]; then
        cat "$secrets"
        return 0
    fi
    mkdir -p "$CONFIG_DIR"
    local generated
    generated=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 32)
    printf '%s' "$generated" >"$secrets"
    chmod 600 "$secrets"
    printf '%s' "$generated"
}

# ---------------------------------------------------------------------------
# 4-8. Chaîne de construction
# ---------------------------------------------------------------------------

install_toolchain() {
    step "Outils de développement (uv, pnpm)"

    if ! command -v uv >/dev/null 2>&1 && [[ ! -x "$HOME/.local/bin/uv" ]]; then
        if ! sudo dnf install -y uv >/dev/null 2>&1; then
            info "installation de uv depuis astral.sh"
            run bash -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'
        fi
    fi
    export PATH="$HOME/.local/bin:$PATH"
    (( DRY_RUN )) || command -v uv >/dev/null 2>&1 || die "uv introuvable après installation"
    ok "uv $( (( DRY_RUN )) || uv --version 2>/dev/null | awk '{print $2}')"

    # Python 3.12 : Fedora 43 livre une version plus récente ; uv installe la
    # sienne, ce qui garde le projet identique au reste du monorepo.
    run uv python install 3.12
    ok "Python 3.12 disponible pour le projet"

    if ! command -v pnpm >/dev/null 2>&1; then
        run_soft sudo corepack enable pnpm || run_soft corepack enable pnpm \
            || run sudo npm install -g pnpm
    fi
    (( DRY_RUN )) || command -v pnpm >/dev/null 2>&1 || die "pnpm introuvable après installation"
    ok "pnpm prêt"
}

build_contracts() {
    step "Contrats FlatBuffers (flatc + génération)"
    info "première fois : compilation de flatc (~3 min)"
    run "$REPO_DIR/contracts/toolchain/build-flatc.sh"
    run python3 "$REPO_DIR/contracts/generate.py"
    ok "contrats générés (Python + TypeScript)"
}

install_python_deps() {
    step "Dépendances Python du projet"
    cd "$REPO_DIR"
    if [[ "$SEPARATOR" == demucs ]]; then
        # Sans GPU, la roue PyTorch « cpu » économise ~2,5 Go de bibliothèques
        # CUDA inutiles (uv ≥ 0.6 ; ignoré silencieusement par les versions
        # plus anciennes).
        if [[ "$GPU_MODE" == cuda ]]; then
            export UV_TORCH_BACKEND=auto
            info "installation avec PyTorch CUDA + Demucs (plusieurs Go)"
        else
            export UV_TORCH_BACKEND=cpu
            info "installation avec PyTorch (processeur) + Demucs"
        fi
        run uv sync --all-packages --all-extras
    else
        run uv sync --all-packages
    fi
    ok "environnement Python installé (.venv)"
}

build_ui() {
    step "Interface web (build de production)"
    cd "$REPO_DIR"
    run pnpm install --frozen-lockfile
    run pnpm -r build
    (( DRY_RUN )) || [[ -f "$REPO_DIR/hosts/web/ui/dist/index.html" ]] \
        || die "le build de l'interface n'a rien produit"
    ok "interface compilée (servie par l'API : une seule adresse)"
}

# ---------------------------------------------------------------------------
# 9. Configuration
# ---------------------------------------------------------------------------

write_config() {
    step "Configuration locale"
    mkdir -p "$CONFIG_DIR" "$DATA_DIR/blobs"
    chmod 700 "$CONFIG_DIR"

    local secret db_password email password
    if [[ -f "$ENV_FILE" ]] && grep -q '^ORPHEE_SECRET_KEY=' "$ENV_FILE"; then
        secret=$(grep '^ORPHEE_SECRET_KEY=' "$ENV_FILE" | cut -d= -f2-)
        info "secret de session existant conservé"
    else
        secret=$(tr -dc 'A-Za-z0-9_-' </dev/urandom | head -c 64)
    fi
    db_password=$(load_or_create_db_password)

    email=$USER_EMAIL
    password=$USER_PASSWORD
    if [[ -z "$email" ]] && [[ -f "$ENV_FILE" ]]; then
        email=$(grep '^ORPHEE_BOOTSTRAP_USER_EMAIL=' "$ENV_FILE" | cut -d= -f2- || true)
    fi
    [[ -n "$email" ]] || email=$(ask "Identifiant (adresse e-mail, locale)" "${USER:-orphee}@localhost")
    if [[ -z "$password" ]] && [[ -f "$ENV_FILE" ]]; then
        password=$(grep '^ORPHEE_BOOTSTRAP_USER_PASSWORD=' "$ENV_FILE" | cut -d= -f2- || true)
    fi
    if [[ -z "$password" ]]; then
        password=$(ask_secret "Mot de passe (vide = généré)")
        if [[ -z "$password" ]]; then
            password=$(tr -dc 'a-z0-9' </dev/urandom | head -c 14)
            GENERATED_PASSWORD=$password
        fi
    fi

    local db_url="postgresql+asyncpg://$DEFAULT_DB_USER:$db_password@127.0.0.1:5432/$DEFAULT_DB_NAME"

    if (( DRY_RUN )); then
        info "écriture de $ENV_FILE"
        return 0
    fi
    cat >"$ENV_FILE" <<CONFIG
# Configuration Orphée — poste local. Généré par install/orphee-install.sh.
# Modifiable à la main : \`orphee restart\` applique les changements.

# --- Emplacements ------------------------------------------------------------
ORPHEE_REPO=$REPO_DIR
ORPHEE_PORT=$PORT
ORPHEE_UI_DIST=$REPO_DIR/hosts/web/ui/dist
ORPHEE_BLOB_ROOT=$DATA_DIR/blobs

# --- Accès -------------------------------------------------------------------
# L'interface n'écoute que sur la machine (127.0.0.1) : rien n'est exposé au
# réseau. Voir le guide (§Accès depuis un autre appareil) pour ouvrir au LAN.
ORPHEE_ENV=prod
ORPHEE_LOG_JSON=false
ORPHEE_SECRET_KEY=$secret
ORPHEE_COOKIE_SECURE=false
ORPHEE_BOOTSTRAP_USER_EMAIL=$email
ORPHEE_BOOTSTRAP_USER_PASSWORD=$password

# --- Base de données ---------------------------------------------------------
ORPHEE_DATABASE_URL=$db_url

# --- Traitement --------------------------------------------------------------
# separator : demucs (qualité, GPU/CPU costaud) | bandsplit (rapide, dégradé)
ORPHEE_SEPARATOR=$SEPARATOR
ORPHEE_SEPARATOR_QUALITY=false
ORPHEE_QUEUE=sync
ORPHEE_MAX_UPLOAD_MB=400
ORPHEE_MAX_AUDIO_DURATION_S=1800
CONFIG
    chmod 600 "$ENV_FILE"
    ok "configuration écrite : $ENV_FILE"
}

run_migrations() {
    step "Schéma de la base (migrations)"
    cd "$REPO_DIR/hosts/web/api"
    if (( DRY_RUN )); then
        info "uv run alembic upgrade head"
        return 0
    fi
    set -a; # shellcheck disable=SC1090
    . "$ENV_FILE"; set +a
    uv run alembic upgrade head
    ok "base à jour ($(uv run alembic current 2>/dev/null | tail -1))"
}

# ---------------------------------------------------------------------------
# 10-11. Service, lanceur, commande
# ---------------------------------------------------------------------------

install_cli() {
    step "Commande « orphee »"
    mkdir -p "$BIN_DIR"
    run install -m 755 "$SCRIPT_DIR/orphee" "$BIN_DIR/orphee"
    ok "commande installée : $BIN_DIR/orphee"
    if ! printf '%s' ":$PATH:" | grep -q ":$BIN_DIR:"; then
        warn "$BIN_DIR n'est pas dans le PATH — ajoutez à ~/.bashrc :
        export PATH=\"\$HOME/.local/bin:\$PATH\""
    fi
}

install_service() {
    (( INSTALL_SERVICE )) || { info "service systemd ignoré (--no-service)"; return 0; }
    step "Service systemd (utilisateur)"
    mkdir -p "$UNIT_DIR"
    if (( DRY_RUN )); then
        info "unité $UNIT_DIR/orphee.service"
        return 0
    fi
    cat >"$UNIT_DIR/orphee.service" <<UNIT
[Unit]
Description=Orphée — studio local (interface web sur http://127.0.0.1:$PORT)
Documentation=file://$REPO_DIR/docs/GUIDE-FEDORA.md
After=network-online.target

[Service]
Type=exec
WorkingDirectory=$REPO_DIR/hosts/web/api
EnvironmentFile=$ENV_FILE
ExecStart=$(command -v uv) run --project $REPO_DIR uvicorn app.main:app_factory \\
    --factory --host 127.0.0.1 --port $PORT
Restart=on-failure
RestartSec=3
# Les analyses (Demucs) sont longues : laisser le temps de finir proprement.
TimeoutStopSec=60

[Install]
WantedBy=default.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable orphee.service >/dev/null
    ok "service « orphee » installé et activé"

    if (( ENABLE_LINGER )); then
        run_soft loginctl enable-linger "$USER" >/dev/null 2>&1 \
            && ok "démarrage automatique à l'allumage du PC" \
            || warn "impossible d'activer le démarrage automatique (loginctl)"
    fi
}

install_desktop_entry() {
    mkdir -p "$DESKTOP_DIR"
    (( DRY_RUN )) && { info "raccourci $DESKTOP_DIR/orphee.desktop"; return 0; }
    cat >"$DESKTOP_DIR/orphee.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Orphée
GenericName=Studio de transcription musicale
Comment=Séparation de pistes, partition, accords et instruments
Exec=$BIN_DIR/orphee open
Icon=$REPO_DIR/hosts/web/ui/public/favicon.svg
Terminal=false
Categories=AudioVideo;Audio;Music;
Keywords=musique;transcription;partition;accords;
DESKTOP
    run_soft update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
    ok "raccourci ajouté au menu des applications"
}

# ---------------------------------------------------------------------------
# 12-13. Démarrage et bibliothèque
# ---------------------------------------------------------------------------

start_and_verify() {
    step "Démarrage et vérification"
    if (( DRY_RUN )); then
        info "systemctl --user restart orphee && attente de /health"
        return 0
    fi
    if (( INSTALL_SERVICE )); then
        systemctl --user restart orphee.service
    else
        warn "service non installé : démarrez avec « orphee start »"
        return 0
    fi

    local attempt
    for attempt in $(seq 1 60); do
        if curl -fsS --max-time 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
            ok "API en ligne sur http://127.0.0.1:$PORT"
            break
        fi
        if (( attempt == 60 )); then
            err "l'API n'a pas démarré en 60 s. Journal :"
            journalctl --user -u orphee.service -n 30 --no-pager >&2 || true
            die "démarrage impossible"
        fi
        sleep 1
    done

    curl -fsS "http://127.0.0.1:$PORT/" 2>/dev/null | grep -qi "<!doctype html" \
        && ok "interface web servie" \
        || warn "l'interface ne répond pas encore (build manquant ?)"
}

bootstrap_instruments() {
    step "Bibliothèque d'instruments"
    if [[ "$INSTRUMENTS" == none ]]; then
        info "ignorée (--instruments none) — à lancer plus tard : orphee instruments"
        return 0
    fi
    if (( DRY_RUN )); then
        info "python -m app.bootstrap_instruments --index"
        return 0
    fi
    cd "$REPO_DIR/hosts/web/api"
    set -a; # shellcheck disable=SC1090
    . "$ENV_FILE"; set +a

    local args=(--index)
    if [[ "$INSTRUMENTS" == curated ]]; then
        args+=(--limit 40)
        info "indexation d'une sélection de 40 instruments (~3 min)"
        info "la bibliothèque complète (188) : orphee instruments --all"
    else
        info "indexation complète : 188 instruments, 20 à 40 min"
    fi
    uv run python -m app.bootstrap_instruments "${args[@]}" | tail -3
    ok "bibliothèque prête"
}

summary() {
    local url="http://127.0.0.1:$PORT"
    printf '\n%s%s  Orphée est installé.%s\n\n' "$C_GREEN" "$C_BOLD" "$C_RESET"
    printf '   %sInterface%s      %s\n' "$C_DIM" "$C_RESET" "$url"
    printf '   %sIdentifiant%s    %s\n' "$C_DIM" "$C_RESET" \
        "$(grep '^ORPHEE_BOOTSTRAP_USER_EMAIL=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- || echo '—')"
    if [[ -n "${GENERATED_PASSWORD:-}" ]]; then
        printf '   %sMot de passe%s   %s%s%s  %s(généré — notez-le)%s\n' \
            "$C_DIM" "$C_RESET" "$C_BOLD" "$GENERATED_PASSWORD" "$C_RESET" "$C_DIM" "$C_RESET"
    fi
    printf '\n   %sCommandes%s\n' "$C_DIM" "$C_RESET"
    printf '     orphee open        ouvrir l'\''interface\n'
    printf '     orphee status      état du studio\n'
    printf '     orphee logs -f     journal en direct\n'
    printf '     orphee doctor      diagnostic complet\n'
    printf '     orphee --help      toutes les commandes\n'
    printf '\n   %sGuide complet : %s/docs/GUIDE-FEDORA.md%s\n\n' \
        "$C_DIM" "$REPO_DIR" "$C_RESET"
}

# ---------------------------------------------------------------------------
# Enchaînement
# ---------------------------------------------------------------------------

main() {
    parse_args "$@"
    banner
    (( DRY_RUN )) && warn "mode --dry-run : aucune commande ne sera exécutée"

    check_system
    detect_hardware
    install_system_packages
    setup_database
    install_toolchain
    build_contracts
    install_python_deps
    build_ui
    write_config
    run_migrations
    install_cli
    install_service
    install_desktop_entry
    start_and_verify
    bootstrap_instruments

    (( DRY_RUN )) || summary
}

main "$@"
