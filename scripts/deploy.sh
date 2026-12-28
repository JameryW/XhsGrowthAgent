#!/usr/bin/env bash
# deploy.sh — 容器化部署脚本 for Personal Growth OS
# 用法: ./scripts/deploy.sh [rebuild|deploy|start|stop|restart|status|backup|restore]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

# 从 .env 读取配置
set -a; source "$PROJECT_DIR/.env"; set +a

NET="xhs-net"
BACKEND_IMG="localhost/xhs-growth:latest"
RIPPLE_IMG="localhost/ripple-service:local"
PG_IMG="pgvector/pgvector:pg15"
PG_VOL="xhs-pgdata"
PG_USER="xhs"
PG_DB="xhs_growth"
BACKUP_DIR="$PROJECT_DIR/.backups"

# ── Postgres 管理 ──

wait_for_postgres() {
    local timeout="${1:-60}"
    echo ">>> 等待 PostgreSQL 就绪（最多 ${timeout}s）..."
    for i in $(seq 1 "$timeout"); do
        if podman exec postgres-xhs pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1 \
            && podman exec postgres-xhs psql -U "$PG_USER" -d "$PG_DB" -Atqc "SELECT 1" 2>/dev/null | grep -qx 1; then
            echo "  PostgreSQL 已就绪 (${i}s)"
            return 0
        fi
        sleep 1
    done
    echo "  PostgreSQL 在 ${timeout}s 内未就绪 — 检查日志: podman logs postgres-xhs" >&2
    return 1
}

cmd_ensure_postgres() {
    # 确保 Postgres 容器运行，带 pgvector 支持
    if podman ps --filter name=postgres-xhs --format '{{.Names}}' | grep -q postgres-xhs; then
        wait_for_postgres
        return 0
    fi

    # 容器不存在（已停止或已删除）— 检查是否需要恢复
    if podman ps -a --filter name=postgres-xhs --format '{{.Names}}' | grep -q postgres-xhs; then
        echo ">>> 启动已有 Postgres 容器..."
        podman start postgres-xhs
        wait_for_postgres
        return 0
    fi

    echo ">>> 创建 Postgres 容器（pgvector: $PG_IMG）..."
    podman run -d \
        --name postgres-xhs \
        --network "$NET" \
        --restart always \
        -p 5432:5432 \
        -e POSTGRES_USER="$PG_USER" \
        -e POSTGRES_PASSWORD="$PG_USER" \
        -e POSTGRES_DB="$PG_DB" \
        -v "$PG_VOL:/var/lib/postgresql/data" \
        "$PG_IMG"
    wait_for_postgres
}

# ── 备份与恢复 ──

cmd_backup() {
    # 备份 Postgres 数据到 .backups/ 目录
    mkdir -p "$BACKUP_DIR"
    TIMESTAMP=$(date +%Y%m%d_%H%M%S)
    BACKUP_FILE="$BACKUP_DIR/xhs_growth_${TIMESTAMP}.sql.gz"

    if ! podman ps --filter name=postgres-xhs --format '{{.Names}}' | grep -q postgres-xhs; then
        echo "错误: Postgres 容器未运行，无法备份"
        exit 1
    fi

    echo ">>> 备份 Postgres 数据..."
    podman exec postgres-xhs pg_dump -U "$PG_USER" "$PG_DB" | gzip > "$BACKUP_FILE"
    SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
    echo ">>> 备份完成: $BACKUP_FILE ($SIZE)"

    # 保留最近 5 个备份
    ls -t "$BACKUP_DIR"/xhs_growth_*.sql.gz | tail -n +6 | xargs -r rm --
    echo ">>> 保留最近 5 个备份"
}

cmd_restore() {
    # 从最近的备份恢复 Postgres 数据
    LATEST=$(ls -t "$BACKUP_DIR"/xhs_growth_*.sql.gz 2>/dev/null | sed -n '1p')
    if [ -z "$LATEST" ]; then
        echo "错误: 没有找到备份文件（$BACKUP_DIR/xhs_growth_*.sql.gz）"
        exit 1
    fi

    echo ">>> 将从备份恢复: $LATEST"
    read -p "确认恢复？这将覆盖当前数据 [y/N] " confirm
    if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
        echo "取消恢复"
        exit 0
    fi

    # 确保 Postgres 运行
    cmd_ensure_postgres
    sleep 2

    # 终止现有连接并恢复
    echo ">>> 恢复数据..."
    podman exec postgres-xhs psql -U "$PG_USER" -d postgres -c \
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$PG_DB' AND pid <> pg_backend_pid();" 2>/dev/null || true
    podman exec postgres-xhs psql -U "$PG_USER" -d postgres -c "DROP DATABASE IF EXISTS $PG_DB;"
    podman exec postgres-xhs psql -U "$PG_USER" -d postgres -c "CREATE DATABASE $PG_DB;"

    gunzip -c "$LATEST" | podman exec -i postgres-xhs psql -U "$PG_USER" -d "$PG_DB" 2>&1 | tail -5
    echo ">>> 恢复完成"
}

# ── 子命令 ──

# Wait for the backend health endpoint, up to ~60s. The backend loads the
# embedding model on startup (~13s observed), so the old 10s/15s polls raced
# it and printed "后端未响应" even on a successful deploy. Returns non-zero
# on timeout so `set -e` surfaces a real failure instead of silently proceeding.
wait_for_backend() {
    local timeout="${1:-60}"
    echo ">>> 等待后端就绪（最多 ${timeout}s）..."
    for i in $(seq 1 "$timeout"); do
        if curl -sf http://localhost:8889/api/system/health >/dev/null 2>&1; then
            echo "  后端已就绪 (${i}s)"
            return 0
        fi
        sleep 1
    done
    echo "  后端在 ${timeout}s 内未就绪 — 检查日志: podman logs xhs-growth" >&2
    return 1
}

cmd_frontend() {
    echo ">>> 构建前端..."
    (cd "$PROJECT_DIR/frontend" && npm run build)
    echo ">>> 前端构建完成"
}

cmd_rebuild() {
    cmd_frontend
    echo ">>> 重新构建后端镜像..."
    podman build -t "$BACKEND_IMG" "$PROJECT_DIR"
    echo ">>> 镜像构建完成: $BACKEND_IMG"
}

cmd_stop() {
    echo ">>> 停止所有服务..."
    podman stop xhs-growth 2>/dev/null || true
    podman rm   xhs-growth 2>/dev/null || true
    podman stop ripple-service 2>/dev/null || true
    podman rm   ripple-service 2>/dev/null || true
    echo ">>> 后端和 Ripple 已停止（Postgres 保持运行）"
}

cmd_start() {
    echo ">>> 确保 $NET 存在..."
    podman network exists "$NET" 2>/dev/null || podman network create "$NET"

    # Chrome runs on the host while the backend runs in this bridge network.
    # Podman injects the reachable host.containers.internal mapping. Do not
    # replace it with the bridge gateway: rootless Podman uses a separate host
    # address, while the network gateway rejects host-bound CDP connections.

    # HF embedding model cache on the host — seeded from the image on first run,
    # then persists across rebuilds. (Image also bakes a seed copy as fallback.)
    mkdir -p "$PROJECT_DIR/.hf-cache"

    # 确保 Postgres 运行
    cmd_ensure_postgres

    # ponytail: generate a stable ENCRYPTION_KEY for credential Fernet encryption
    # if .env doesn't have one. Persisted back so redeploys decrypt the same DB.
    if [[ -z "${ENCRYPTION_KEY:-}" ]]; then
        GENERATED_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
        echo "" >> "$PROJECT_DIR/.env"
        echo "# Auto-generated by deploy.sh — used to encrypt account_credentials" >> "$PROJECT_DIR/.env"
        echo "ENCRYPTION_KEY=$GENERATED_KEY" >> "$PROJECT_DIR/.env"
        export ENCRYPTION_KEY="$GENERATED_KEY"
        echo ">>> 已生成 ENCRYPTION_KEY 并写入 .env（请妥善保管）"
    fi

    # Shared service token for trusted in-mesh calls (omp bridge / omp
    # extension → backend API). Generated once and persisted like ENCRYPTION_KEY.
    if [[ -z "${XHS_SERVICE_TOKEN:-}" ]]; then
        GENERATED_TOKEN=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
        echo "# Auto-generated by deploy.sh — in-mesh service auth (omp → API)" >> "$PROJECT_DIR/.env"
        echo "XHS_SERVICE_TOKEN=$GENERATED_TOKEN" >> "$PROJECT_DIR/.env"
        export XHS_SERVICE_TOKEN="$GENERATED_TOKEN"
        echo ">>> 已生成 XHS_SERVICE_TOKEN 并写入 .env"
    fi

    echo ">>> 启动 Ripple CAS..."
    podman run -d \
        --name ripple-service \
        --network "$NET" \
        --restart always \
        -p 8080:8080 \
        --health-cmd "python -c \"import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz').status==200 else 1)\"" \
        --health-interval 15s \
        --health-timeout 3s \
        --health-retries 10 \
        --health-start-period 10s \
        -e RIPPLE_PHASE_TIMEOUT_INIT="${RIPPLE_PHASE_TIMEOUT_INIT:-300}" \
        -e RIPPLE_INIT_MERGED=true \
        -e RIPPLE_LLM_MODEL_PLATFORM="${RIPPLE_LLM_MODEL_PLATFORM:-openai}" \
        -e RIPPLE_LLM_MODEL_NAME="${RIPPLE_LLM_MODEL_NAME}" \
        -e RIPPLE_LLM_API_KEY="${RIPPLE_LLM_API_KEY}" \
        -e RIPPLE_LLM_URL="${RIPPLE_LLM_URL:-}" \
        "$RIPPLE_IMG"

    echo ">>> 等待 Ripple 就绪..."
    for i in $(seq 1 15); do
        if curl -sf http://localhost:8080/healthz >/dev/null 2>&1; then
            echo "  Ripple 已就绪 (${i}s)"
            break
        fi
        sleep 1
    done
    # Patch llm_config.yaml: add max_tokens and json_mode to prevent truncated/malformed LLM output.
    # Send it through stdin so the API key never appears in command arguments or deployment logs.
    podman exec -i ripple-service sh -c 'cat > /app/llm_config.yaml' <<LLMEOF
_default:
  model_platform: ${RIPPLE_LLM_MODEL_PLATFORM:-openai}
  model_name: ${RIPPLE_LLM_MODEL_NAME:-}
  api_key: ${RIPPLE_LLM_API_KEY:-}
  temperature: 0.7
  max_retries: 3
  url: ${RIPPLE_LLM_URL:-}
  max_tokens: 8192
  json_mode: true
_providers:
  topology:
    impl: synthetic
    model: ba
    n: 100
    seed: 42
LLMEOF
    echo "  Ripple LLM config written (credentials redacted)"

    # Some rootless Podman hosts do not have the DNSName CNI plugin enabled.
    # Resolve the service containers once and inject stable hosts entries so
    # the backend can initialize Postgres/Ripple connections at startup.
    POSTGRES_IP=$(podman inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' postgres-xhs)
    RIPPLE_IP=$(podman inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' ripple-service)
    if [[ -z "$POSTGRES_IP" || -z "$RIPPLE_IP" ]]; then
        echo "错误: 无法解析 PostgreSQL/Ripple 容器 IP" >&2
        exit 1
    fi

    echo ">>> 启动 Personal Growth OS 后端..."
    # Production defaults: Creator Center only, list-first, no public-note-page crawl.
    podman run -d \
        --name xhs-growth \
        --network "$NET" \
        --restart always \
        -p 8889:8889 \
        --add-host "postgres-xhs:${POSTGRES_IP}" \
        --add-host "ripple-service:${RIPPLE_IP}" \
        -e ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}" \
        -e OPENAI_API_KEY="${OPENAI_API_KEY:-}" \
        -e DEEPSEEK_API_KEY="${DEEPSEEK_API_KEY:-}" \
        -e DASHSCOPE_API_KEY="${DASHSCOPE_API_KEY:-}" \
        -e XIAOMIMIMO_API_KEY="${XIAOMIMIMO_API_KEY:-}" \
        -e XIAOMIMIMO_BASE_URL="${XIAOMIMIMO_BASE_URL:-}" \
        -e XUNFEI_API_KEY="${XUNFEI_API_KEY:-}" \
        -e XUNFEI_BASE_URL="${XUNFEI_BASE_URL:-}" \
        -e MAGPIE_API_KEY="${MAGPIE_API_KEY:-magpie}" \
        -e MAGPIE_BASE_URL="${MAGPIE_BASE_URL:-http://10.0.0.10:3425/v1}" \
        -e XHS_FAN_RELATION_PATH="${XHS_FAN_RELATION_PATH:-}" \
        -e XHS_CONTEXT_CACHE_BREAKPOINT="${XHS_CONTEXT_CACHE_BREAKPOINT:-}" \
        -e XHS_SAIM_ENFORCEMENT="${XHS_SAIM_ENFORCEMENT:-}" \
        -e XHS_HETEROGENEOUS_JUDGE="${XHS_HETEROGENEOUS_JUDGE:-}" \
        -e XHS_HARNESS_POLICY="${XHS_HARNESS_POLICY:-}" \
        -e XHS_SCHEDULER_TICK_SECONDS="${XHS_SCHEDULER_TICK_SECONDS:-}" \
        -e XHS_ADAPTIVE_HARNESS="${XHS_ADAPTIVE_HARNESS:-}" \
        -e XHS_MCP_SERVERS_JSON="${XHS_MCP_SERVERS_JSON:-}" \
        -e XHS_OWNER_USER_ID="${XHS_OWNER_USER_ID:-}" \
        -e X_OAUTH2_ACCESS_TOKEN="${X_OAUTH2_ACCESS_TOKEN:-}" \
        -e X_API_BASE_URL="${X_API_BASE_URL:-}" \
        -e XHS_POLISH_GATE="${XHS_POLISH_GATE:-}" \
        -e XHS_LOCAL_GUARD="${XHS_LOCAL_GUARD:-}" \
        -e XHS_LOCAL_GUARD_TOKEN_REQUIRED="${XHS_LOCAL_GUARD_TOKEN_REQUIRED:-}" \
        -e XHS_LOCAL_BOOT_TOKEN_PATH="${XHS_LOCAL_BOOT_TOKEN_PATH:-}" \
        -e XHS_LOCAL_ALLOWED_ORIGINS="${XHS_LOCAL_ALLOWED_ORIGINS:-}" \
        -e XHS_INTERLOCK_PREFLIGHT="${XHS_INTERLOCK_PREFLIGHT:-}" \
        -e XHS_JEV_GATE="${XHS_JEV_GATE:-}" \
        -e XHS_CLAIM_AUDIT="${XHS_CLAIM_AUDIT:-}" \
        -e XHS_MATRIX_COLLISION="${XHS_MATRIX_COLLISION:-}" \
        -e XHS_STRESS_GOVERNOR="${XHS_STRESS_GOVERNOR:-}" \
        -e XHS_EVERGREEN_REVIVAL="${XHS_EVERGREEN_REVIVAL:-}" \
        -e XHS_GAP_HINTS="${XHS_GAP_HINTS:-}" \
        -e XHS_ABSTENTION_GATE="${XHS_ABSTENTION_GATE:-}" \
        -e XHS_DM_TWO_HOP="${XHS_DM_TWO_HOP:-}" \
        -e XHS_COMPLETION_AUDIT="${XHS_COMPLETION_AUDIT:-}" \
        -e XHS_CARD_REWIND="${XHS_CARD_REWIND:-}" \
        -e XHS_TOOL_RECOVERY="${XHS_TOOL_RECOVERY:-}" \
        -e XHS_LONG_ARTICLE="${XHS_LONG_ARTICLE:-}" \
        -e XHS_BOOST_ADVISOR="${XHS_BOOST_ADVISOR:-}" \
        -e XHS_SURFACE_PRINT="${XHS_SURFACE_PRINT:-}" \
        -e XHS_EVIDENCE_DESCRIPTOR="${XHS_EVIDENCE_DESCRIPTOR:-}" \
        -e XHS_OBLIGATION_LEDGER="${XHS_OBLIGATION_LEDGER:-}" \
        -e XHS_AUTO_APPROVE_REHEARSAL="${XHS_AUTO_APPROVE_REHEARSAL:-}" \
        -e AUTO_APPROVE_LOW_RISK="${AUTO_APPROVE_LOW_RISK:-}" \
        -e XHS_REPLY_GUARD="${XHS_REPLY_GUARD:-}" \
        -e XHS_GEO_SCORING="${XHS_GEO_SCORING:-}" \
        -e XHS_DM_UPLIFT="${XHS_DM_UPLIFT:-}" \
        -e XHS_MEMORY_CHAIN="${XHS_MEMORY_CHAIN:-}" \
        -e XHS_VISUAL_MEMORY="${XHS_VISUAL_MEMORY:-}" \
        -e XHS_TOOL_BUDGET="${XHS_TOOL_BUDGET:-}" \
        -e XHS_COOKIE="${XHS_COOKIE:-}" \
        -e XHS_USER_ID="${XHS_USER_ID:-}" \
        -e XHS_EMBED_MODEL="${XHS_EMBED_MODEL:-}" \
        -e XHS_EMBED_DIMS="${XHS_EMBED_DIMS:-}" \
        -e XHS_EMBED_BASE_URL="${XHS_EMBED_BASE_URL:-}" \
        -e XHS_MEMORY_SCAN="${XHS_MEMORY_SCAN:-}" \
        -e XHS_AUDIENCE_CALIBRATION="${XHS_AUDIENCE_CALIBRATION:-}" \
        -e XHS_AMORTIZED_QUESTIONS="${XHS_AMORTIZED_QUESTIONS:-}" \
        -e XHS_REMIND="${XHS_REMIND:-}" \
        -e XHS_EVO_MEMORY="${XHS_EVO_MEMORY:-}" \
        -e XHS_PULSE_MEMORY="${XHS_PULSE_MEMORY:-}" \
        -e XHS_TOOL_DESCRIPTION_GUARD="${XHS_TOOL_DESCRIPTION_GUARD:-}" \
        -e XHS_CONFLICT_CLAIMS="${XHS_CONFLICT_CLAIMS:-}" \
        -e XHS_MOSAIC_BUDGET="${XHS_MOSAIC_BUDGET:-}" \
        -e XHS_GEO_MATRIX="${XHS_GEO_MATRIX:-}" \
        -e XHS_FORK_ISOLATION="${XHS_FORK_ISOLATION:-}" \
        -e XHS_AFFTOM="${XHS_AFFTOM:-}" \
        -e XHS_EPIC_MEMORY="${XHS_EPIC_MEMORY:-}" \
        -e XHS_RULE_REANCHOR="${XHS_RULE_REANCHOR:-}" \
        -e XHS_SCOPE_MEMORY="${XHS_SCOPE_MEMORY:-}" \
        -e XHS_LOCAL_CLIP="${XHS_LOCAL_CLIP:-}" \
        -e XHS_INTENT_FLOW="${XHS_INTENT_FLOW:-}" \
        -e HF_HOME=/opt/hf-cache \
        -e HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}" \
        -e XHS_USE_BROWSER="${XHS_USE_BROWSER:-false}" \
        -e XHS_CHROME_PROFILES_DIR="${XHS_CHROME_PROFILES_DIR:-$PROJECT_DIR/.chrome-profiles}" \
        -e XHS_CDP_BASE_PORT="${XHS_CDP_BASE_PORT:-9222}" \
        -e XHS_CDP_ENDPOINT="${XHS_CDP_ENDPOINT:-}" \
        -e XHS_ENGAGEMENT_COOLDOWN_SECONDS="${XHS_ENGAGEMENT_COOLDOWN_SECONDS:-5}" \
        -e XHS_BROWSER_ACTION_COOLDOWN_SECONDS="${XHS_BROWSER_ACTION_COOLDOWN_SECONDS:-20}" \
        -e XHS_PUBLISH_COOLDOWN_SECONDS="${XHS_PUBLISH_COOLDOWN_SECONDS:-90}" \
        -e XHS_ENGAGEMENT_ACCOUNT_COOLDOWN_SECONDS="${XHS_ENGAGEMENT_ACCOUNT_COOLDOWN_SECONDS:-30}" \
        -e XHS_QR_LOGIN_COOLDOWN_SECONDS="${XHS_QR_LOGIN_COOLDOWN_SECONDS:-900}" \
        -e XHS_QR_RISK_BLOCK_SECONDS="${XHS_QR_RISK_BLOCK_SECONDS:-3600}" \
        -e XHS_CDP_PUBLISH_LOCK_TIMEOUT_S="${XHS_CDP_PUBLISH_LOCK_TIMEOUT_S:-600}" \
        -e XHS_CDP_ENGAGEMENT_LOCK_TIMEOUT_S="${XHS_CDP_ENGAGEMENT_LOCK_TIMEOUT_S:-120}" \
        -e XHS_CDP_LOGIN_LOCK_TIMEOUT_S="${XHS_CDP_LOGIN_LOCK_TIMEOUT_S:-45}" \
        -e XHS_ALLOW_OUTBOUND_DM="${XHS_ALLOW_OUTBOUND_DM:-0}" \
        -e XHS_DM_DAILY_LIMIT="${XHS_DM_DAILY_LIMIT:-20}" \
        -e XHS_COMMENT_REPLY_DAILY_LIMIT="${XHS_COMMENT_REPLY_DAILY_LIMIT:-50}" \
        -e CREATOR_STATS_SYNC_INTERVAL_HOURS="${CREATOR_STATS_SYNC_INTERVAL_HOURS:-24}" \
        -e CREATOR_STATS_SCHEDULED_FORCE_LIGHT="${CREATOR_STATS_SCHEDULED_FORCE_LIGHT:-1}" \
        -e CREATOR_STATS_DEEP_EVERY_N_RUNS="${CREATOR_STATS_DEEP_EVERY_N_RUNS:-0}" \
        -e CREATOR_STATS_SAFE_MODE="${CREATOR_STATS_SAFE_MODE:-1}" \
        -e CREATOR_STATS_MAX_LIST_PAGES="${CREATOR_STATS_MAX_LIST_PAGES:-3}" \
        -e CREATOR_STATS_MAX_DETAIL_VISITS="${CREATOR_STATS_MAX_DETAIL_VISITS:-2}" \
        -e CREATOR_STATS_MIN_REFRESH_HOURS="${CREATOR_STATS_MIN_REFRESH_HOURS:-18}" \
        -e CREATOR_STATS_SYNC_COOLDOWN_MINUTES="${CREATOR_STATS_SYNC_COOLDOWN_MINUTES:-45}" \
        -e CREATOR_STATS_AUTH_FAIL_COOLDOWN_MINUTES="${CREATOR_STATS_AUTH_FAIL_COOLDOWN_MINUTES:-120}" \
        -e CREATOR_STATS_SKIP_DAY_CHANCE="${CREATOR_STATS_SKIP_DAY_CHANCE:-0.25}" \
        -e CREATOR_STATS_STARTUP_DELAY_MIN_SECONDS="${CREATOR_STATS_STARTUP_DELAY_MIN_SECONDS:-600}" \
        -e CREATOR_STATS_STARTUP_DELAY_MAX_SECONDS="${CREATOR_STATS_STARTUP_DELAY_MAX_SECONDS:-2400}" \
        -e CREATOR_STATS_PRE_RUN_DELAY_MIN_SECONDS="${CREATOR_STATS_PRE_RUN_DELAY_MIN_SECONDS:-45}" \
        -e CREATOR_STATS_PRE_RUN_DELAY_MAX_SECONDS="${CREATOR_STATS_PRE_RUN_DELAY_MAX_SECONDS:-240}" \
        -e CREATOR_STATS_PERIOD_7D_CHANCE="${CREATOR_STATS_PERIOD_7D_CHANCE:-0.35}" \
        -e CREATOR_STATS_POST_SUCCESS_LONG_BREAK_CHANCE="${CREATOR_STATS_POST_SUCCESS_LONG_BREAK_CHANCE:-0.18}" \
        -e CREATOR_STATS_RISK_SKIP_NEXT_CHANCE="${CREATOR_STATS_RISK_SKIP_NEXT_CHANCE:-0.85}" \
        -e CREATOR_STATS_MAX_SUCCESSFUL_CRAWLS_PER_WEEK="${CREATOR_STATS_MAX_SUCCESSFUL_CRAWLS_PER_WEEK:-3}" \
        -e CREATOR_STATS_INFRA_RETRY_MINUTES="${CREATOR_STATS_INFRA_RETRY_MINUTES:-30}" \
        -e CREATOR_STATS_PAGE_BUDGET_RETRY_MINUTES="${CREATOR_STATS_PAGE_BUDGET_RETRY_MINUTES:-15}" \
        -e CREATOR_STATS_CDP_BUSY_RETRY_MINUTES="${CREATOR_STATS_CDP_BUSY_RETRY_MINUTES:-10}" \
        -e CREATOR_STATS_REUSE_TAB_CHANCE="${CREATOR_STATS_REUSE_TAB_CHANCE:-0.65}" \
        -e CREATOR_STATS_MAX_OPEN_PAGES="${CREATOR_STATS_MAX_OPEN_PAGES:-8}" \
        -e CREATOR_STATS_HYGIENE_MAX_CLOSE="${CREATOR_STATS_HYGIENE_MAX_CLOSE:-3}" \
        -e RIPPLE_BASE_URL=http://ripple-service:8080 \
        -e RIPPLE_API_TOKEN="${RIPPLE_API_TOKEN:-}" \
        -e RIPPLE_ENABLED=true \
        -e RIPPLE_DEFAULT_MAX_WAVES="${RIPPLE_DEFAULT_MAX_WAVES:-3}" \
        -e RIPPLE_DEFAULT_SIMULATION_HORIZON="${RIPPLE_DEFAULT_SIMULATION_HORIZON:-12h}" \
        -e RIPPLE_MAX_WAVES="${RIPPLE_MAX_WAVES:-3}" \
        -e RIPPLE_SIMULATION_HORIZON="${RIPPLE_SIMULATION_HORIZON:-12h}" \
        -e RIPPLE_ENSEMBLE_RUNS="${RIPPLE_ENSEMBLE_RUNS:-1}" \
        -e RIPPLE_REQUEST_TIMEOUT="${RIPPLE_REQUEST_TIMEOUT:-300}" \
        -e RIPPLE_WORKFLOW_TIMEOUT="${RIPPLE_WORKFLOW_TIMEOUT:-1800}" \
        -e RIPPLE_BACKGROUND="${RIPPLE_BACKGROUND:-1}" \
        -e RIPPLE_PHASE_TIMEOUT_INIT="${RIPPLE_PHASE_TIMEOUT_INIT:-300}" \
        -e RIPPLE_LLM_MODEL_PLATFORM="${RIPPLE_LLM_MODEL_PLATFORM:-openai}" \
        -e RIPPLE_LLM_MODEL="${RIPPLE_LLM_MODEL:-opencode-go/deepseek-v4.1-flash}" \
        -e RIPPLE_LLM_MODEL_NAME="${RIPPLE_LLM_MODEL_NAME:-}" \
        -e RIPPLE_LLM_API_KEY="${RIPPLE_LLM_API_KEY:-}" \
        -e RIPPLE_LLM_URL="${RIPPLE_LLM_URL:-}" \
        -e POSTGRES_URI="${POSTGRES_URI:-postgresql://xhs:xhs@postgres-xhs:5432/xhs_growth}" \
        -e XHS_PUBLIC_ID_SECRET="${XHS_PUBLIC_ID_SECRET:-}" \
        -e XHS_SHOWCASE_PUBLIC_IDS="${XHS_SHOWCASE_PUBLIC_IDS:-}" \
        -e ENCRYPTION_KEY="${ENCRYPTION_KEY}" \
        -e XHS_SERVICE_TOKEN="${XHS_SERVICE_TOKEN}" \
        -e TAVILY_API_KEY="${TAVILY_API_KEY:-}" \
        -e NOTIFICATION_WEBHOOK_URL="${NOTIFICATION_WEBHOOK_URL:-}" \
        -e REDIS_URI="${REDIS_URI:-redis://redis:6379/0}" \
        -e XHS_LATENCY_LOG="${XHS_LATENCY_LOG:-0}" \
        -e OMP_CWD="${OMP_CWD:-/app}" \
        -v "$PROJECT_DIR/frontend/dist:/app/frontend/dist:ro" \
        -v "$PROJECT_DIR/.hf-cache:/opt/hf-cache" \
        "$BACKEND_IMG"

    wait_for_backend

    echo ">>> 所有服务已启动"
    cmd_status
}

cmd_restart() {
    cmd_stop
    cmd_start
}

cmd_status() {
    echo ">>> 服务状态:"
    podman ps -a --filter name=xhs-growth --filter name=ripple-service --filter name=postgres-xhs --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
    echo ""
    echo ">>> 健康检查:"
    curl -s http://localhost:8889/api/system/health 2>/dev/null | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)['data']['checks']
    for k, v in d.items():
        status = v.get('status', '?')
        msg = v.get('message', v.get('reason', ''))
        print(f'  {k}: {status} — {msg}')
except:
    print('  后端未响应')
" || echo "  后端未响应"
    echo ""
    echo ">>> Ripple LLM config:"
    curl -s http://localhost:8080/healthz 2>/dev/null | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print(f'  healthz: {d.get(\"status\")}')
except:
    print('  Ripple 未响应')
" || echo "  Ripple 未响应"
}

cmd_deploy() {
    # 部署前自动备份
    if podman ps --filter name=postgres-xhs --format '{{.Names}}' | grep -q postgres-xhs; then
        echo ">>> 部署前自动备份..."
        cmd_backup
    fi

    # Frontend: skip rebuild when no source is newer than dist/ (saves ~20s).
    # Set FORCE_FRONTEND=1 to always rebuild.
    if [ "${FORCE_FRONTEND:-}" = "1" ]; then
        cmd_frontend
    elif [ -d "$PROJECT_DIR/frontend/dist" ]; then
        NEWEST_DIST=$(find "$PROJECT_DIR/frontend/dist" -type f -printf '%T@\n' 2>/dev/null | sort -rn | sed -n '1p')
        NEWEST_SRC=$(find "$PROJECT_DIR/frontend/src" "$PROJECT_DIR/frontend/index.html" "$PROJECT_DIR/frontend/package.json" "$PROJECT_DIR/frontend/vite.config.ts" -type f -newermt "@0" -printf '%T@\n' 2>/dev/null | sort -rn | sed -n '1p')
        if [ -n "$NEWEST_SRC" ] && [ -n "$NEWEST_DIST" ] && [ "$(printf '%s\n' "$NEWEST_SRC" "$NEWEST_DIST" | sort -rn | sed -n '1p')" = "$NEWEST_DIST" ]; then
            echo ">>> 前端源码未变更，跳过构建"
        else
            cmd_frontend
        fi
    else
        cmd_frontend
    fi

    # ponytail: skip image rebuild when only frontend changed — saves ~60s
    # Set SKIP_REBUILD=1 to force skip; auto-detects via .py mtime vs image creation
    REBUILT=0
    if [ "${SKIP_REBUILD:-}" = "1" ]; then
        echo ">>> 跳过镜像构建（SKIP_REBUILD=1）"
    elif ! podman image exists "$BACKEND_IMG" 2>/dev/null; then
        echo ">>> 镜像不存在，首次构建..."
        podman build -t "$BACKEND_IMG" "$PROJECT_DIR"
        REBUILT=1
    else
        # 用 epoch 比较时间：`podman inspect` 的 Created 是 UTC 字符串，
        # 直接交给 `find -newermt` 会被按本地时区解析（CST=UTC+8），
        # 导致每次更新代码后都误判「后端有变更」而重建镜像。
        IMAGE_EPOCH=$(podman inspect "$BACKEND_IMG" --format '{{.Created.Unix}}' 2>/dev/null)
        if [ -z "$IMAGE_EPOCH" ]; then
            # 老版本 podman 不支持 .Created.Unix：回退到字符串，并显式标注 UTC
            IMAGE_TS=$(podman inspect "$BACKEND_IMG" --format '{{.Created}}' 2>/dev/null)
            if [ -n "$IMAGE_TS" ]; then
                IMAGE_EPOCH=$(date -u -d "$(echo "$IMAGE_TS" | cut -d. -f1) UTC" +%s 2>/dev/null || true)
            fi
        fi
        CHANGED=""
        if [ -n "$IMAGE_EPOCH" ]; then
            CHANGED=$(find "$PROJECT_DIR/backend" -name "*.py" -newermt "@$IMAGE_EPOCH" -type f -print -quit 2>/dev/null)
        fi
        if [ -n "$CHANGED" ]; then
            echo ">>> 检测到后端代码变更（$(basename "$CHANGED")），重建镜像..."
            podman build -t "$BACKEND_IMG" "$PROJECT_DIR"
            REBUILT=1
        else
            echo ">>> 后端代码未变更，跳过镜像构建"
        fi
    fi

    # When the image was rebuilt, `podman restart` is WRONG — it reuses the old
    # container's filesystem layers, so new backend code never takes effect.
    # Must stop+rm+run to pick up the new image. For frontend-only deploys the
    # dist directory is a bind mount read by nginx on every request, so no
    # container restart is needed. Restarting xhs-growth and ripple-service in
    # that order also leaves `--add-host ripple-service:<old IP>` stale after
    # Ripple gains a new container IP; skip restarts entirely to avoid both the
    # downtime and that stale-DNS regression.
    if podman ps -a --filter name=xhs-growth --format '{{.Names}}' | grep -q xhs-growth; then
        if [ "$REBUILT" = "1" ]; then
            echo ">>> 镜像已重建，重新创建容器以加载新代码..."
            podman stop xhs-growth 2>/dev/null || true
            podman rm   xhs-growth 2>/dev/null || true
            podman stop ripple-service 2>/dev/null || true
            podman rm   ripple-service 2>/dev/null || true
            cmd_start
            return
        else
            if podman ps --filter name=xhs-growth --format '{{.Names}}' | grep -qx xhs-growth; then
                echo ">>> 镜像未变更，仅更新前端 dist（bind mount）— 后端保持运行，零中断"
            else
                echo ">>> 镜像未变更；后端容器未运行，启动后端容器..."
                podman start xhs-growth
            fi
        fi
    else
        cmd_start
        return
    fi

    wait_for_backend

    echo ">>> 部署完成"
    cmd_status
}

# ── 入口 ──

CMD="${1:-status}"

case "$CMD" in
    rebuild) cmd_rebuild ;;
    deploy)  cmd_deploy ;;
    start)   cmd_start ;;
    stop)    cmd_stop ;;
    restart) cmd_restart ;;
    status)  cmd_status ;;
    backup)  cmd_backup ;;
    restore) cmd_restore ;;
    *)
        echo "用法: $0 [rebuild|deploy|start|stop|restart|status|backup|restore]"
        echo ""
        echo "  rebuild  — 构建前端 + 重新构建后端镜像"
        echo "  deploy   — 备份数据 + 构建前端 + 重建镜像 + 重启服务（安全一键部署）"
        echo "  start    — 启动所有服务（Postgres + Ripple + 后端）"
        echo "  stop     — 停止后端和 Ripple（Postgres 保持运行）"
        echo "  restart  — 停止 + 重新启动"
        echo "  status   — 查看服务状态和健康检查"
        echo "  backup   — 备份 Postgres 数据到 .backups/（保留最近 5 个）"
        echo "  restore  — 从最近备份恢复 Postgres 数据"
        exit 1
        ;;
esac
