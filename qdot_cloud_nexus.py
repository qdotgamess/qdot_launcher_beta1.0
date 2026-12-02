"""
QDot Launcher OS — Unified FastAPI Cloud Nexus
© 2026 QDot Games. All Rights Reserved.
Support & Diamond Top-Up Verification: contact.qdotgames@gmail.com
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from supabase import Client, create_client

from qdot_prob_core import (
    DynamicWorldDirector,
    PatternMemoryTracker,
    PositionEvaluator,
    QDotBrainOrchestrator,
)

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
PORT = int(os.getenv("PORT", "10000"))

_supabase_client: Client | None = None


def get_db() -> Client:
    global _supabase_client
    if _supabase_client is None:
        if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
            raise RuntimeError("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY environment variables.")
        _supabase_client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    return _supabase_client


# ============================================================================
# SECURITY, HASHING, EMOJI STRIPPER & VELOCITY GUARD
# ============================================================================

USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_]{3,24}$")
EMOJI_REGEX = re.compile(
    "["
    "\U0001F600-\U0001F64F"
    "\U0001F300-\U0001F5FF"
    "\U0001F680-\U0001F6FF"
    "\U0001F1E0-\U0001F1FF"
    "\U00002700-\U000027BF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA70-\U0001FAFF"
    "\U00002600-\U000026FF"
    "\U00002B50-\U00002B55"
    "\u200d\ufe0f"
    "]+",
    flags=re.UNICODE,
)

_VELOCITY_WINDOW_SEC = 60.0
_VELOCITY_MAX_EVENTS = 15
_VELOCITY_MAX_GOLD_PER_MIN = 50000
_velocity_tracker: dict[str, list[tuple[float, int]]] = {}


def hash_secret(raw_value: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", raw_value.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_secret(raw_value: str, stored_hash: str) -> bool:
    try:
        scheme, salt, hex_digest = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", raw_value.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), hex_digest)
    except Exception:
        return False


def generate_recovery_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    blocks = ["".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(4)]
    return "-".join(blocks)


def mask_recovery_code(code: str) -> str:
    parts = code.split("-")
    if len(parts) == 4:
        return f"XXXX-XXXX-XXXX-{parts[3]}"
    return "XXXX-XXXX-XXXX-XXXX"


def strip_emojis_strict(text: str) -> str:
    cleaned = EMOJI_REGEX.sub("", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def log_security_anomaly(username: str, action_type: str, detail: dict[str, Any]) -> None:
    try:
        db = get_db()
        db.table("operator_audit_logs").insert(
            {
                "operator_username": "SYSTEM_VELOCITY_GUARD",
                "action_type": action_type,
                "target_username": username,
                "payload": detail,
            }
        ).execute()
    except Exception:
        pass


def check_velocity_guard(username: str, gold_amount: int) -> None:
    now = time.time()
    key = username.lower().strip()
    history = [entry for entry in _velocity_tracker.get(key, []) if now - entry[0] <= _VELOCITY_WINDOW_SEC]
    total_gold = sum(entry[1] for entry in history) + gold_amount

    if len(history) >= _VELOCITY_MAX_EVENTS or total_gold > _VELOCITY_MAX_GOLD_PER_MIN:
        _velocity_tracker[key] = history
        log_security_anomaly(
            username,
            "VELOCITY_GUARD_TRIGGERED",
            {
                "events_in_window": len(history) + 1,
                "attempted_gold": gold_amount,
                "window_total_gold": total_gold,
            },
        )
        raise HTTPException(status_code=429, detail="VELOCITY_GUARD_LIMIT_EXCEEDED")

    history.append((now, gold_amount))
    _velocity_tracker[key] = history


def get_player_by_username(username: str) -> dict[str, Any]:
    db = get_db()
    res = (
        db.table("players")
        .select("*")
        .eq("username_lower", username.strip().lower())
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="PLAYER_NOT_FOUND")
    return res.data[0]


def sanitize_player_profile(player: dict[str, Any]) -> dict[str, Any]:
    safe = dict(player)
    safe.pop("password_hash", None)
    safe.pop("secret_code_hash", None)
    return safe


def require_operator(operator_username: str, operator_password: str | None = None) -> dict[str, Any]:
    op = get_player_by_username(operator_username)
    if not op.get("is_operator") or op.get("is_banned"):
        raise HTTPException(status_code=403, detail="UNAUTHORIZED_OPERATOR")
    if operator_password is not None:
        if not verify_secret(operator_password, op["password_hash"]):
            log_security_anomaly(
                operator_username,
                "OPERATOR_AUTH_FAILED",
                {"reason": "Invalid operator password on privileged action"},
            )
            raise HTTPException(status_code=403, detail="INVALID_OPERATOR_CREDENTIALS")
    return op


# ============================================================================
# PYDANTIC REQUEST SCHEMAS
# ============================================================================

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=24)
    password: str = Field(..., min_length=6, max_length=128)
    recovery_email: str | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class BindEmailRequest(BaseModel):
    username: str
    password: str
    recovery_email: str


class RecoverCodeRequest(BaseModel):
    username: str
    secret_code: str
    new_password: str = Field(..., min_length=6, max_length=128)


class RecoverTicketRequest(BaseModel):
    username: str
    recovery_email: str
    notes: str | None = None


class StorePurchaseRequest(BaseModel):
    username: str
    game_id: str
    idempotency_key: str | None = None


class IapPurchaseRequest(BaseModel):
    username: str
    game_id: str
    item_sku: str
    item_name: str
    diamond_cost: int = Field(..., gt=0)
    idempotency_key: str | None = None


class CheckinRequest(BaseModel):
    username: str


class AwardGoldRequest(BaseModel):
    username: str
    source: str
    gold_amount: int = Field(..., ge=0, le=50000)
    xp_amount: int = Field(0, ge=0, le=100000)
    elo_delta: int = Field(0, ge=-200, le=200)


class PromoRedeemRequest(BaseModel):
    username: str
    promo_code: str


class BountyClaimRequest(BaseModel):
    username: str
    bounty_id: str


class TournamentJoinRequest(BaseModel):
    username: str
    tournament_id: str
    idempotency_key: str | None = None


class CloudSaveSyncRequest(BaseModel):
    username: str
    game_id: str
    save_slot: str = "auto"
    state_data: dict[str, Any] = Field(default_factory=dict)
    checkpoint_meta: dict[str, Any] = Field(default_factory=dict)
    device_label: str | None = None


class ReplaySaveRequest(BaseModel):
    game_id: str
    username: str
    opponent_username: str | None = None
    outcome: str
    final_score: int = 0
    duration_sec: int = 0
    telemetry_moves: list[dict[str, Any]] = Field(default_factory=list)


class BrainEvaluateRequest(BaseModel):
    candidates: list[dict[str, Any]]
    state_advantage: float = 0.0
    branching_factor: int = 8
    score_deficit: float = 0.0
    remaining_turns: int = 10
    opponent_pattern_shift: float = 0.0
    personality: str = "Tactician"
    skill_rating: int = 1000
    seed: int | None = None
    include_world_event: bool = False


class FriendRequestModel(BaseModel):
    requester_username: str
    addressee_username: str


class FriendRespondModel(BaseModel):
    username: str
    requester_username: str
    action: str  # ACCEPT | BLOCK | DECLINE


class BadgeEquipRequest(BaseModel):
    username: str
    badge_id: str | None = None


class SendMessageRequest(BaseModel):
    channel_type: str = "GLOBAL"  # GLOBAL | DM
    sender_username: str
    recipient_username: str | None = None
    body: str = Field(..., min_length=1, max_length=1000)


class OperatorTreasuryTransferRequest(BaseModel):
    operator_username: str
    operator_password: str
    confirmation_phrase: str
    target_username: str
    amount: int
    reference_note: str
    idempotency_key: str


class OperatorPublishGameRequest(BaseModel):
    operator_username: str
    game_id: str
    title: str
    tagline: str = ""
    genre: str = "Action"
    version: str = "1.0.0"
    status: str = "ACTIVE"
    currency_type: str = "FREE"
    price: int = Field(0, ge=0)
    package_size_kb: int = Field(120, ge=1)
    intro_manifest: dict[str, Any] = Field(default_factory=dict)
    package_manifest: dict[str, Any] = Field(default_factory=dict)
    package_code: str


class OperatorGameStatusRequest(BaseModel):
    operator_username: str
    game_id: str
    status: str


class OperatorBadgeCreateRequest(BaseModel):
    operator_username: str
    name: str
    description: str = ""
    icon_url: str | None = None
    icon_name: str | None = None
    accent_color: str = "#00FF88"


class OperatorBadgeAssignRequest(BaseModel):
    operator_username: str
    target_username: str
    badge_id: str
    action: str = "GRANT"  # GRANT | REVOKE


class OperatorTournamentCreateRequest(BaseModel):
    operator_username: str
    title: str
    game_id: str
    entry_currency: str = "FREE"
    entry_fee: int = Field(0, ge=0)
    prize_pool_gold: int = Field(0, ge=0)
    prize_pool_diamonds: int = Field(0, ge=0)
    max_players: int = Field(64, ge=2)
    starts_at: str | None = None
    ends_at: str | None = None


class OperatorBroadcastRequest(BaseModel):
    operator_username: str
    banner_text: str
    min_version: str | None = None
    kill_switches: dict[str, bool] | None = None


class OperatorPromoCreateRequest(BaseModel):
    operator_username: str
    promo_code: str
    reward_gold: int = Field(0, ge=0, le=50000)
    reward_xp: int = Field(0, ge=0, le=50000)
    max_uses: int = Field(100, ge=1)


class OperatorModerationRequest(BaseModel):
    operator_username: str
    target_username: str
    action: str  # BAN | UNBAN | MUTE | UNMUTE


class OperatorRecoveryApproveRequest(BaseModel):
    operator_username: str
    ticket_id: str
    approve: bool
    new_password: str | None = None


class OperatorSnapshotRestoreRequest(BaseModel):
    operator_username: str
    operator_password: str
    snapshot: dict[str, Any]


# ============================================================================
# FASTAPI APPLICATION & GLOBAL ERROR SHIELD
# ============================================================================

app = FastAPI(title="QDot Cloud Nexus", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_brain = QDotBrainOrchestrator()
_ghost_tracker = PatternMemoryTracker()
_world_director = DynamicWorldDirector()
_pos_eval = PositionEvaluator()


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"ok": False, "error": str(exc.detail)},
    )


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"ok": False, "error": f"INTERNAL_SERVER_ERROR: {type(exc).__name__}: {exc}"},
    )


@app.get("/api/v2/health")
async def health_check() -> dict[str, Any]:
    return {
        "ok": True,
        "service": "QDot Cloud Nexus",
        "brand": "QDot Games",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ============================================================================
# AUTH & 3-TIER RECOVERY ENDPOINTS (USERNAME-ONLY, ZERO UIDS)
# ============================================================================

@app.post("/api/v2/auth/register")
async def auth_register(req: RegisterRequest) -> dict[str, Any]:
    username = req.username.strip()
    if not USERNAME_REGEX.match(username):
        raise HTTPException(status_code=400, detail="INVALID_USERNAME_FORMAT")

    db = get_db()
    existing = db.table("players").select("id").eq("username_lower", username.lower()).limit(1).execute()
    if existing.data:
        raise HTTPException(status_code=409, detail="USERNAME_ALREADY_TAKEN")

    secret_code = generate_recovery_code()
    is_op = username.lower() == "loyalwq"

    payload = {
        "username": username,
        "username_lower": username.lower(),
        "password_hash": hash_secret(req.password),
        "secret_code_hash": hash_secret(secret_code),
        "secret_code_display": mask_recovery_code(secret_code),
        "recovery_email": req.recovery_email.strip() if req.recovery_email else None,
        "is_operator": is_op,
        "presence_status": "ONLINE",
        "active_activity": "Exploring QDot OS",
        "ai_ghost_profile": dict(PatternMemoryTracker.DEFAULT_PROFILE),
    }
    inserted = db.table("players").insert(payload).execute()
    player = sanitize_player_profile(inserted.data[0])

    db.table("global_activity_feed").insert(
        {
            "event_type": "PLAYER_JOINED",
            "username": username,
            "headline": f"{username} joined QDot Launcher OS",
            "metadata": {},
        }
    ).execute()

    return {
        "ok": True,
        "player": player,
        "one_time_secret_code": secret_code,
        "notice": "Save your 16-character Secret Recovery Code offline. It is shown only once.",
    }


@app.post("/api/v2/auth/login")
async def auth_login(req: LoginRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    if player.get("is_banned"):
        raise HTTPException(status_code=403, detail="ACCOUNT_BANNED")

    if not verify_secret(req.password, player["password_hash"]):
        raise HTTPException(status_code=401, detail="INVALID_CREDENTIALS")

    db = get_db()
    db.table("players").update(
        {"presence_status": "ONLINE", "active_activity": "In QDot OS"}
    ).eq("id", player["id"]).execute()

    equipped_badge = None
    if player.get("equipped_badge_id"):
        b_res = (
            db.table("badges_catalog")
            .select("*")
            .eq("badge_id", player["equipped_badge_id"])
            .limit(1)
            .execute()
        )
        if b_res.data:
            equipped_badge = b_res.data[0]

    owned_res = db.table("player_library").select("game_id, matches_played, wins, best_score, acquired_at").eq("username", player["username"]).execute()

    safe_player = sanitize_player_profile(player)
    safe_player["presence_status"] = "ONLINE"
    return {
        "ok": True,
        "player": safe_player,
        "equipped_badge": equipped_badge,
        "owned_games": owned_res.data or [],
    }


@app.post("/api/v2/auth/bind-email")
async def auth_bind_email(req: BindEmailRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    if not verify_secret(req.password, player["password_hash"]):
        raise HTTPException(status_code=401, detail="INVALID_CREDENTIALS")

    db = get_db()
    db.table("players").update({"recovery_email": req.recovery_email.strip()}).eq("id", player["id"]).execute()
    return {"ok": True, "username": player["username"], "recovery_email": req.recovery_email.strip()}


@app.post("/api/v2/auth/recover-code")
async def auth_recover_with_code(req: RecoverCodeRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    normalized_code = req.secret_code.strip().upper()
    if not verify_secret(normalized_code, player["secret_code_hash"]):
        raise HTTPException(status_code=401, detail="INVALID_RECOVERY_CODE")

    db = get_db()
    db.table("players").update({"password_hash": hash_secret(req.new_password)}).eq("id", player["id"]).execute()
    return {"ok": True, "username": player["username"], "message": "Password reset successfully."}


@app.post("/api/v2/auth/recover-ticket")
async def auth_recover_ticket(req: RecoverTicketRequest) -> dict[str, Any]:
    db = get_db()
    res = db.table("recovery_tickets").insert(
        {
            "username": req.username.strip(),
            "contact_email": req.recovery_email.strip(),
            "status": "OPEN",
            "notes": req.notes or "Manual recovery ticket submitted via QDot Launcher OS.",
        }
    ).execute()
    return {"ok": True, "ticket": res.data[0]}


# ============================================================================
# STORE, OTA PACKAGES & LIBRARY (0 DEFAULT GAMES)
# ============================================================================

@app.get("/api/v2/store/catalog")
async def get_store_catalog() -> dict[str, Any]:
    db = get_db()
    res = (
        db.table("store_catalog")
        .select(
            "game_id, title, tagline, genre, version, status, currency_type, price, "
            "package_size_kb, intro_manifest, package_manifest, checksum, created_at, updated_at"
        )
        .in_("status", ["ACTIVE", "MAINTENANCE"])
        .order("created_at", desc=True)
        .execute()
    )
    return {"ok": True, "games": res.data or []}


@app.post("/api/v2/store/purchase")
async def purchase_store_game(req: StorePurchaseRequest) -> dict[str, Any]:
    db = get_db()
    idem = req.idempotency_key or f"store-{req.username.lower()}-{req.game_id}-{uuid.uuid4().hex[:12]}"
    rpc_res = db.rpc(
        "rpc_purchase_store_game",
        {
            "p_idempotency_key": idem,
            "p_username": req.username.strip(),
            "p_game_id": req.game_id.strip(),
        },
    ).execute()

    result = rpc_res.data
    if not isinstance(result, dict) or not result.get("ok"):
        raise HTTPException(status_code=400, detail=(result or {}).get("error", "PURCHASE_FAILED"))
    return result


@app.get("/api/v2/library/{username}")
async def get_player_library(username: str) -> dict[str, Any]:
    player = get_player_by_username(username)
    db = get_db()
    lib_res = db.table("player_library").select("*").eq("username", player["username"]).execute()
    entries = lib_res.data or []
    if not entries:
        return {"ok": True, "username": player["username"], "library": []}

    game_ids = [e["game_id"] for e in entries]
    cat_res = (
        db.table("store_catalog")
        .select("game_id, title, tagline, genre, version, status, package_size_kb, intro_manifest, package_manifest, checksum")
        .in_("game_id", game_ids)
        .execute()
    )
    cat_map = {g["game_id"]: g for g in (cat_res.data or [])}

    merged = []
    for entry in entries:
        g = cat_map.get(entry["game_id"], {})
        merged.append({**entry, "game": g})
    return {"ok": True, "username": player["username"], "library": merged}


@app.get("/api/v2/library/download/{game_id}")
async def download_ota_game(game_id: str, username: str = Query(...)) -> dict[str, Any]:
    player = get_player_by_username(username)
    if player.get("is_banned"):
        raise HTTPException(status_code=403, detail="ACCOUNT_BANNED")

    db = get_db()
    owned = (
        db.table("player_library")
        .select("id")
        .eq("username", player["username"])
        .eq("game_id", game_id)
        .limit(1)
        .execute()
    )
    if not owned.data:
        raise HTTPException(status_code=403, detail="GAME_NOT_OWNED")

    pkg = (
        db.table("store_catalog")
        .select("game_id, title, version, status, intro_manifest, package_manifest, package_code, checksum")
        .eq("game_id", game_id)
        .limit(1)
        .execute()
    )
    if not pkg.data:
        raise HTTPException(status_code=404, detail="GAME_NOT_FOUND")

    game_data = pkg.data[0]
    if game_data.get("status") == "MAINTENANCE":
        raise HTTPException(status_code=503, detail="GAME_IN_MAINTENANCE")

    return {"ok": True, "package": game_data}


# ============================================================================
# CROSS-GAME IAP, DUAL-CURRENCY & IMMUTABLE LEDGER
# ============================================================================

@app.post("/api/v2/iap/purchase")
async def execute_in_game_iap(req: IapPurchaseRequest) -> dict[str, Any]:
    db = get_db()
    idem = req.idempotency_key or f"iap-{req.username.lower()}-{req.game_id}-{req.item_sku}-{uuid.uuid4().hex[:10]}"
    rpc_res = db.rpc(
        "rpc_execute_in_game_iap",
        {
            "p_idempotency_key": idem,
            "p_username": req.username.strip(),
            "p_game_id": req.game_id.strip(),
            "p_item_sku": req.item_sku.strip(),
            "p_item_name": req.item_name.strip(),
            "p_diamond_cost": req.diamond_cost,
        },
    ).execute()

    result = rpc_res.data
    if not isinstance(result, dict) or not result.get("ok"):
        raise HTTPException(status_code=400, detail=(result or {}).get("error", "IAP_FAILED"))
    return result


@app.get("/api/v2/iap/receipts/{username}")
async def get_iap_receipts(username: str) -> dict[str, Any]:
    player = get_player_by_username(username)
    db = get_db()
    res = (
        db.table("iap_receipts")
        .select("*")
        .eq("username", player["username"])
        .order("purchased_at", desc=True)
        .execute()
    )
    return {"ok": True, "username": player["username"], "receipts": res.data or []}


@app.get("/api/v2/ledger/{username}")
async def get_player_ledger(username: str) -> dict[str, Any]:
    player = get_player_by_username(username)
    db = get_db()
    d_res = (
        db.table("diamond_ledger")
        .select("*")
        .eq("username", player["username"])
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )
    g_res = (
        db.table("gold_ledger")
        .select("*")
        .eq("username", player["username"])
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )
    return {
        "ok": True,
        "username": player["username"],
        "diamonds": player["diamonds"],
        "gold_coins": player["gold_coins"],
        "diamond_ledger": d_res.data or [],
        "gold_ledger": g_res.data or [],
    }


# ============================================================================
# PROGRESSION, BOUNTIES, TOURNAMENTS, REPLAYS & BRAIN
# ============================================================================

@app.post("/api/v2/progression/checkin")
async def daily_checkin(req: CheckinRequest) -> dict[str, Any]:
    db = get_db()
    rpc_res = db.rpc("rpc_daily_checkin", {"p_username": req.username.strip()}).execute()
    result = rpc_res.data
    if not isinstance(result, dict) or not result.get("ok"):
        raise HTTPException(status_code=400, detail=(result or {}).get("error", "CHECKIN_FAILED"))
    return result


@app.post("/api/v2/progression/award-gold")
async def award_verified_gold(req: AwardGoldRequest) -> dict[str, Any]:
    check_velocity_guard(req.username, req.gold_amount)
    db = get_db()
    rpc_res = db.rpc(
        "rpc_award_verified_gold",
        {
            "p_username": req.username.strip(),
            "p_source": req.source.strip(),
            "p_gold_amount": req.gold_amount,
            "p_xp_amount": req.xp_amount,
            "p_elo_delta": req.elo_delta,
        },
    ).execute()
    result = rpc_res.data
    if not isinstance(result, dict) or not result.get("ok"):
        raise HTTPException(status_code=400, detail=(result or {}).get("error", "AWARD_GOLD_FAILED"))
    return result


@app.post("/api/v2/progression/promo")
async def redeem_promo_code(req: PromoRedeemRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    if player.get("is_banned"):
        raise HTTPException(status_code=403, detail="ACCOUNT_BANNED")

    code_key = f"promo:{req.promo_code.strip().upper()}"
    db = get_db()
    cfg_res = db.table("system_config").select("*").eq("config_key", code_key).limit(1).execute()
    if not cfg_res.data:
        raise HTTPException(status_code=404, detail="INVALID_PROMO_CODE")

    promo = cfg_res.data[0]["config_value"]
    claimed_by = promo.get("claimed_by", [])
    if player["username"] in claimed_by:
        raise HTTPException(status_code=400, detail="PROMO_ALREADY_CLAIMED")
    if len(claimed_by) >= int(promo.get("max_uses", 0)):
        raise HTTPException(status_code=400, detail="PROMO_EXHAUSTED")

    reward_gold = int(promo.get("reward_gold", 0))
    reward_xp = int(promo.get("reward_xp", 0))

    rpc_res = db.rpc(
        "rpc_award_verified_gold",
        {
            "p_username": player["username"],
            "p_source": f"PROMO:{req.promo_code.strip().upper()}",
            "p_gold_amount": reward_gold,
            "p_xp_amount": reward_xp,
            "p_elo_delta": 0,
        },
    ).execute()

    claimed_by.append(player["username"])
    promo["claimed_by"] = claimed_by
    db.table("system_config").update({"config_value": promo, "updated_at": datetime.now(timezone.utc).isoformat()}).eq("config_key", code_key).execute()

    return {"ok": True, "promo_code": req.promo_code.strip().upper(), "award": rpc_res.data}


@app.get("/api/v2/bounties/{username}")
async def get_daily_bounties(username: str) -> dict[str, Any]:
    player = get_player_by_username(username)
    db = get_db()
    bounties = db.table("daily_bounties").select("*").eq("is_active", True).order("created_at", desc=True).execute()
    claims = db.table("player_bounty_claims").select("bounty_id").eq("username", player["username"]).execute()
    claimed_ids = {c["bounty_id"] for c in (claims.data or [])}

    enriched = []
    for b in (bounties.data or []):
        enriched.append({**b, "claimed": b["bounty_id"] in claimed_ids})
    return {"ok": True, "bounties": enriched}


@app.post("/api/v2/bounties/claim")
async def claim_daily_bounty(req: BountyClaimRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    db = get_db()
    b_res = db.table("daily_bounties").select("*").eq("bounty_id", req.bounty_id).eq("is_active", True).limit(1).execute()
    if not b_res.data:
        raise HTTPException(status_code=404, detail="BOUNTY_NOT_FOUND")
    bounty = b_res.data[0]

    existing = (
        db.table("player_bounty_claims")
        .select("id")
        .eq("username", player["username"])
        .eq("bounty_id", req.bounty_id)
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=400, detail="BOUNTY_ALREADY_CLAIMED")

    db.table("player_bounty_claims").insert({"username": player["username"], "bounty_id": req.bounty_id}).execute()

    rpc_res = db.rpc(
        "rpc_award_verified_gold",
        {
            "p_username": player["username"],
            "p_source": f"BOUNTY:{bounty['title']}",
            "p_gold_amount": int(bounty["reward_gold"]),
            "p_xp_amount": int(bounty["reward_xp"]),
            "p_elo_delta": 0,
        },
    ).execute()
    return {"ok": True, "bounty_id": req.bounty_id, "reward": rpc_res.data}


@app.get("/api/v2/tournaments")
async def list_tournaments() -> dict[str, Any]:
    db = get_db()
    res = db.table("tournaments").select("*").in_("status", ["UPCOMING", "LIVE"]).order("created_at", desc=True).execute()
    return {"ok": True, "tournaments": res.data or []}


@app.post("/api/v2/tournaments/join")
async def join_tournament(req: TournamentJoinRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    if player.get("is_banned"):
        raise HTTPException(status_code=403, detail="ACCOUNT_BANNED")

    db = get_db()
    t_res = db.table("tournaments").select("*").eq("tournament_id", req.tournament_id).limit(1).execute()
    if not t_res.data:
        raise HTTPException(status_code=404, detail="TOURNAMENT_NOT_FOUND")
    tourney = t_res.data[0]
    if tourney["status"] not in ("UPCOMING", "LIVE"):
        raise HTTPException(status_code=400, detail="TOURNAMENT_CLOSED")

    existing = (
        db.table("tournament_entries")
        .select("id")
        .eq("tournament_id", req.tournament_id)
        .eq("username", player["username"])
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=400, detail="ALREADY_JOINED_TOURNAMENT")

    count_res = db.table("tournament_entries").select("id", count="exact").eq("tournament_id", req.tournament_id).execute()
    if (count_res.count or 0) >= int(tourney["max_players"]):
        raise HTTPException(status_code=400, detail="TOURNAMENT_FULL")

    fee = int(tourney["entry_fee"])
    currency = tourney["entry_currency"]
    tx_id = None

    if currency == "GOLD" and fee > 0:
        if player["gold_coins"] < fee:
            raise HTTPException(status_code=400, detail="INSUFFICIENT_GOLD")
        new_gold = player["gold_coins"] - fee
        db.table("players").update({"gold_coins": new_gold}).eq("id", player["id"]).execute()
        g_tx = db.table("gold_ledger").insert(
            {"username": player["username"], "source": f"TOURNAMENT_ENTRY:{tourney['tournament_id']}", "amount": -fee, "balance_after": new_gold}
        ).execute()
        tx_id = g_tx.data[0]["tx_id"]
    elif currency == "DIAMOND" and fee > 0:
        if player["diamonds"] < fee:
            raise HTTPException(status_code=400, detail="INSUFFICIENT_DIAMONDS")
        idem = req.idempotency_key or f"tourn-{player['username'].lower()}-{req.tournament_id}"
        new_diam = player["diamonds"] - fee
        db.table("players").update({"diamonds": new_diam}).eq("id", player["id"]).execute()
        d_tx = db.table("diamond_ledger").insert(
            {
                "idempotency_key": idem,
                "username": player["username"],
                "tx_type": "TOURNAMENT_ENTRY",
                "amount": -fee,
                "balance_before": player["diamonds"],
                "balance_after": new_diam,
                "reference_note": f"Tournament entry: {tourney['title']}",
            }
        ).execute()
        tx_id = d_tx.data[0]["tx_id"]

    entry = db.table("tournament_entries").insert(
        {"tournament_id": req.tournament_id, "username": player["username"], "tx_id": tx_id}
    ).execute()
    return {"ok": True, "entry": entry.data[0]}


@app.post("/api/v2/saves/sync")
async def sync_cloud_save(req: CloudSaveSyncRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    db = get_db()
    existing = (
        db.table("cloud_saves")
        .select("id, version_seq")
        .eq("username", player["username"])
        .eq("game_id", req.game_id)
        .eq("save_slot", req.save_slot)
        .limit(1)
        .execute()
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    if existing.data:
        next_seq = int(existing.data[0]["version_seq"]) + 1
        res = (
            db.table("cloud_saves")
            .update(
                {
                    "state_data": req.state_data,
                    "checkpoint_meta": req.checkpoint_meta,
                    "device_label": req.device_label,
                    "version_seq": next_seq,
                    "updated_at": now_iso,
                }
            )
            .eq("id", existing.data[0]["id"])
            .execute()
        )
    else:
        res = db.table("cloud_saves").insert(
            {
                "username": player["username"],
                "game_id": req.game_id,
                "save_slot": req.save_slot,
                "state_data": req.state_data,
                "checkpoint_meta": req.checkpoint_meta,
                "device_label": req.device_label,
                "version_seq": 1,
                "updated_at": now_iso,
            }
        ).execute()
    return {"ok": True, "save": res.data[0]}


@app.get("/api/v2/saves/{username}/{game_id}")
async def get_cloud_save(username: str, game_id: str, save_slot: str = "auto") -> dict[str, Any]:
    player = get_player_by_username(username)
    db = get_db()
    res = (
        db.table("cloud_saves")
        .select("*")
        .eq("username", player["username"])
        .eq("game_id", game_id)
        .eq("save_slot", save_slot)
        .limit(1)
        .execute()
    )
    return {"ok": True, "save": res.data[0] if res.data else None}


@app.post("/api/v2/replays/save")
async def save_match_replay(req: ReplaySaveRequest) -> dict[str, Any]:
    player = get_player_by_username(req.username)
    db = get_db()
    res = db.table("match_replays").insert(
        {
            "game_id": req.game_id,
            "username": player["username"],
            "opponent_username": req.opponent_username,
            "outcome": req.outcome.upper(),
            "final_score": req.final_score,
            "duration_sec": req.duration_sec,
            "telemetry_moves": req.telemetry_moves,
        }
    ).execute()

    # Update player's AI Ghost Profile from move telemetry
    updated_ghost = _ghost_tracker.update_ghost_profile(
        player.get("ai_ghost_profile"), req.telemetry_moves
    )
    db.table("players").update({"ai_ghost_profile": updated_ghost}).eq("id", player["id"]).execute()

    return {"ok": True, "replay": res.data[0], "ai_ghost_profile": updated_ghost}


@app.get("/api/v2/replays/{username}")
async def get_match_replays(username: str) -> dict[str, Any]:
    player = get_player_by_username(username)
    db = get_db()
    res = (
        db.table("match_replays")
        .select("*")
        .eq("username", player["username"])
        .order("created_at", desc=True)
        .limit(25)
        .execute()
    )
    return {"ok": True, "replays": res.data or []}


@app.post("/api/v2/brain/evaluate")
async def evaluate_brain(req: BrainEvaluateRequest) -> dict[str, Any]:
    decision = _brain.decide(
        candidates=req.candidates,
        state_advantage=req.state_advantage,
        branching_factor=req.branching_factor,
        score_deficit=req.score_deficit,
        remaining_turns=req.remaining_turns,
        opponent_pattern_shift=req.opponent_pattern_shift,
        personality=req.personality,
        skill_rating=req.skill_rating,
        seed=req.seed,
    )
    world_event = None
    if req.include_world_event:
        world_event = _world_director.generate_world_event(player_elo=req.skill_rating)
    return {"ok": True, "decision": decision, "world_event": world_event}


@app.get("/api/v2/leaderboard")
async def get_leaderboard() -> dict[str, Any]:
    db = get_db()
    res = (
        db.table("players")
        .select("username, xp, elo_rating, season_xp, equipped_badge_id, presence_status")
        .eq("is_banned", False)
        .order("elo_rating", desc=True)
        .limit(10)
        .execute()
    )
    return {"ok": True, "leaderboard": res.data or []}


@app.get("/api/v2/activity/feed")
async def get_activity_feed() -> dict[str, Any]:
    db = get_db()
    res = db.table("global_activity_feed").select("*").order("created_at", desc=True).limit(30).execute()
    cfg = db.table("system_config").select("config_value").eq("config_key", "global_broadcast").limit(1).execute()
    banner = cfg.data[0]["config_value"] if cfg.data else {}
    return {"ok": True, "feed": res.data or [], "broadcast": banner}


# ============================================================================
# SOCIAL, CUSTOM BADGES & PURE-TEXT COMMS
# ============================================================================

@app.get("/api/v2/social/search")
async def search_players(q: str = Query(..., min_length=1)) -> dict[str, Any]:
    db = get_db()
    res = (
        db.table("players")
        .select("username, elo_rating, xp, presence_status, active_activity, equipped_badge_id")
        .ilike("username_lower", f"%{q.strip().lower()}%")
        .eq("is_banned", False)
        .limit(20)
        .execute()
    )
    return {"ok": True, "players": res.data or []}


@app.post("/api/v2/social/request")
async def send_friend_request(req: FriendRequestModel) -> dict[str, Any]:
    requester = get_player_by_username(req.requester_username)
    addressee = get_player_by_username(req.addressee_username)
    if requester["username"] == addressee["username"]:
        raise HTTPException(status_code=400, detail="CANNOT_FRIEND_SELF")

    db = get_db()
    existing = (
        db.table("friendships")
        .select("*")
        .or_(
            f"and(requester_username.eq.{requester['username']},addressee_username.eq.{addressee['username']}),"
            f"and(requester_username.eq.{addressee['username']},addressee_username.eq.{requester['username']})"
        )
        .limit(1)
        .execute()
    )
    if existing.data:
        return {"ok": True, "friendship": existing.data[0], "already_exists": True}

    res = db.table("friendships").insert(
        {
            "requester_username": requester["username"],
            "addressee_username": addressee["username"],
            "status": "PENDING",
        }
    ).execute()
    return {"ok": True, "friendship": res.data[0]}


@app.post("/api/v2/social/respond")
async def respond_friend_request(req: FriendRespondModel) -> dict[str, Any]:
    user = get_player_by_username(req.username)
    requester = get_player_by_username(req.requester_username)
    action = req.action.strip().upper()
    db = get_db()

    if action == "DECLINE":
        db.table("friendships").delete().eq("requester_username", requester["username"]).eq("addressee_username", user["username"]).execute()
        return {"ok": True, "status": "DECLINED"}

    new_status = "ACCEPTED" if action == "ACCEPT" else "BLOCKED"
    res = (
        db.table("friendships")
        .update({"status": new_status, "updated_at": datetime.now(timezone.utc).isoformat()})
        .eq("requester_username", requester["username"])
        .eq("addressee_username", user["username"])
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="FRIEND_REQUEST_NOT_FOUND")
    return {"ok": True, "friendship": res.data[0]}


@app.get("/api/v2/social/friends/{username}")
async def list_friends(username: str) -> dict[str, Any]:
    user = get_player_by_username(username)
    db = get_db()
    res = (
        db.table("friendships")
        .select("*")
        .or_(f"requester_username.eq.{user['username']},addressee_username.eq.{user['username']}")
        .execute()
    )
    return {"ok": True, "username": user["username"], "friendships": res.data or []}


@app.get("/api/v2/badges/{username}")
async def get_player_badges(username: str) -> dict[str, Any]:
    user = get_player_by_username(username)
    db = get_db()
    pb_res = db.table("player_badges").select("*").eq("username", user["username"]).execute()
    rows = pb_res.data or []
    if not rows:
        return {"ok": True, "username": user["username"], "badges": [], "equipped_badge_id": user.get("equipped_badge_id")}

    badge_ids = [r["badge_id"] for r in rows]
    cat_res = db.table("badges_catalog").select("*").in_("badge_id", badge_ids).execute()
    cat_map = {b["badge_id"]: b for b in (cat_res.data or [])}
    enriched = [{**r, "badge": cat_map.get(r["badge_id"])} for r in rows]
    return {
        "ok": True,
        "username": user["username"],
        "equipped_badge_id": user.get("equipped_badge_id"),
        "badges": enriched,
    }


@app.post("/api/v2/badges/equip")
async def equip_badge(req: BadgeEquipRequest) -> dict[str, Any]:
    user = get_player_by_username(req.username)
    db = get_db()
    if req.badge_id:
        owned = (
            db.table("player_badges")
            .select("id")
            .eq("username", user["username"])
            .eq("badge_id", req.badge_id)
            .limit(1)
            .execute()
        )
        if not owned.data:
            raise HTTPException(status_code=403, detail="BADGE_NOT_OWNED")

    db.table("players").update({"equipped_badge_id": req.badge_id}).eq("id", user["id"]).execute()
    return {"ok": True, "username": user["username"], "equipped_badge_id": req.badge_id}


@app.get("/api/v2/comms/messages")
async def get_comms_messages(
    channel_type: str = "GLOBAL",
    username: str | None = None,
    peer_username: str | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    db = get_db()
    ch = channel_type.strip().upper()
    if ch == "GLOBAL":
        res = (
            db.table("messages")
            .select("*")
            .eq("channel_type", "GLOBAL")
            .eq("is_deleted", False)
            .order("created_at", desc=True)
            .limit(min(100, limit))
            .execute()
        )
        return {"ok": True, "messages": list(reversed(res.data or []))}

    if not username or not peer_username:
        raise HTTPException(status_code=400, detail="DM_PARTICIPANTS_REQUIRED")

    res = (
        db.table("messages")
        .select("*")
        .eq("channel_type", "DM")
        .eq("is_deleted", False)
        .or_(
            f"and(sender_username.eq.{username},recipient_username.eq.{peer_username}),"
            f"and(sender_username.eq.{peer_username},recipient_username.eq.{username})"
        )
        .order("created_at", desc=True)
        .limit(min(100, limit))
        .execute()
    )
    return {"ok": True, "messages": list(reversed(res.data or []))}


@app.post("/api/v2/comms/send")
async def send_comms_message(req: SendMessageRequest) -> dict[str, Any]:
    sender = get_player_by_username(req.sender_username)
    if sender.get("is_banned"):
        raise HTTPException(status_code=403, detail="ACCOUNT_BANNED")
    if sender.get("is_muted"):
        raise HTTPException(status_code=403, detail="PLAYER_MUTED")

    clean_body = strip_emojis_strict(req.body)
    if not clean_body:
        raise HTTPException(status_code=400, detail="PURE_TEXT_REQUIRED_NO_EMOJIS")

    ch = req.channel_type.strip().upper()
    recipient_name = None
    if ch == "DM":
        if not req.recipient_username:
            raise HTTPException(status_code=400, detail="RECIPIENT_REQUIRED_FOR_DM")
        recipient = get_player_by_username(req.recipient_username)
        recipient_name = recipient["username"]

    db = get_db()
    res = db.table("messages").insert(
        {
            "channel_type": ch,
            "sender_username": sender["username"],
            "recipient_username": recipient_name,
            "body": clean_body,
        }
    ).execute()
    return {"ok": True, "message": res.data[0]}


# ============================================================================
# STEALTH OPERATOR CONTROL DECK (STRICT is_operator == True)
# ============================================================================

@app.post("/api/v2/operator/treasury/transfer")
async def operator_treasury_transfer(req: OperatorTreasuryTransferRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username, req.operator_password)
    expected_phrase = f"CONFIRM {req.target_username.strip().upper()}"
    if req.confirmation_phrase.strip().upper() != expected_phrase:
        raise HTTPException(status_code=400, detail="CONFIRMATION_PHRASE_MISMATCH")

    db = get_db()
    rpc_res = db.rpc(
        "rpc_operator_diamond_transfer",
        {
            "p_idempotency_key": req.idempotency_key.strip(),
            "p_operator": op["username"],
            "p_target_username": req.target_username.strip(),
            "p_amount": req.amount,
            "p_note": req.reference_note.strip(),
        },
    ).execute()

    result = rpc_res.data
    if not isinstance(result, dict) or not result.get("ok"):
        raise HTTPException(status_code=400, detail=(result or {}).get("error", "TREASURY_TRANSFER_FAILED"))
    return result


@app.post("/api/v2/operator/store/publish")
async def operator_publish_game(req: OperatorPublishGameRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    checksum = hashlib.sha256(req.package_code.encode("utf-8")).hexdigest()
    now_iso = datetime.now(timezone.utc).isoformat()

    db = get_db()
    payload = {
        "game_id": req.game_id.strip(),
        "title": req.title.strip(),
        "tagline": req.tagline.strip(),
        "genre": req.genre.strip(),
        "version": req.version.strip(),
        "status": req.status.strip().upper(),
        "currency_type": req.currency_type.strip().upper(),
        "price": req.price,
        "package_size_kb": req.package_size_kb,
        "intro_manifest": req.intro_manifest,
        "package_manifest": req.package_manifest,
        "package_code": req.package_code,
        "checksum": checksum,
        "updated_at": now_iso,
    }
    res = db.table("store_catalog").upsert(payload, on_conflict="game_id").execute()
    db.table("operator_audit_logs").insert(
        {
            "operator_username": op["username"],
            "action_type": "STORE_PUBLISH_GAME",
            "target_username": None,
            "payload": {"game_id": req.game_id, "version": req.version, "checksum": checksum},
        }
    ).execute()
    db.table("global_activity_feed").insert(
        {
            "event_type": "STORE_RELEASE",
            "username": op["username"],
            "headline": f"New OTA release in QDot Store: {req.title} (v{req.version})",
            "metadata": {"game_id": req.game_id},
        }
    ).execute()
    return {"ok": True, "game": res.data[0]}


@app.post("/api/v2/operator/store/status")
async def operator_update_game_status(req: OperatorGameStatusRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    new_status = req.status.strip().upper()
    if new_status not in ("ACTIVE", "MAINTENANCE", "HIDDEN"):
        raise HTTPException(status_code=400, detail="INVALID_GAME_STATUS")

    db = get_db()
    res = (
        db.table("store_catalog")
        .update({"status": new_status, "updated_at": datetime.now(timezone.utc).isoformat()})
        .eq("game_id", req.game_id.strip())
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="GAME_NOT_FOUND")
    db.table("operator_audit_logs").insert(
        {
            "operator_username": op["username"],
            "action_type": "STORE_STATUS_CHANGE",
            "payload": {"game_id": req.game_id, "status": new_status},
        }
    ).execute()
    return {"ok": True, "game": res.data[0]}


@app.post("/api/v2/operator/badges/create")
async def operator_create_badge(req: OperatorBadgeCreateRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    db = get_db()
    res = db.table("badges_catalog").insert(
        {
            "name": req.name.strip(),
            "description": req.description.strip(),
            "icon_url": req.icon_url,
            "icon_name": req.icon_name,
            "accent_color": req.accent_color,
        }
    ).execute()
    db.table("operator_audit_logs").insert(
        {
            "operator_username": op["username"],
            "action_type": "BADGE_CREATED",
            "payload": {"name": req.name},
        }
    ).execute()
    return {"ok": True, "badge": res.data[0]}


@app.post("/api/v2/operator/badges/assign")
async def operator_assign_badge(req: OperatorBadgeAssignRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    target = get_player_by_username(req.target_username)
    db = get_db()
    action = req.action.strip().upper()

    if action == "REVOKE":
        db.table("player_badges").delete().eq("username", target["username"]).eq("badge_id", req.badge_id).execute()
        if target.get("equipped_badge_id") == req.badge_id:
            db.table("players").update({"equipped_badge_id": None}).eq("id", target["id"]).execute()
    else:
        db.table("player_badges").upsert(
            {
                "username": target["username"],
                "badge_id": req.badge_id,
                "granted_by": op["username"],
            },
            on_conflict="username,badge_id",
        ).execute()

    db.table("operator_audit_logs").insert(
        {
            "operator_username": op["username"],
            "action_type": f"BADGE_{action}",
            "target_username": target["username"],
            "payload": {"badge_id": req.badge_id},
        }
    ).execute()
    return {"ok": True, "username": target["username"], "badge_id": req.badge_id, "action": action}


@app.post("/api/v2/operator/tournaments/create")
async def operator_create_tournament(req: OperatorTournamentCreateRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    db = get_db()
    res = db.table("tournaments").insert(
        {
            "title": req.title.strip(),
            "game_id": req.game_id.strip(),
            "status": "UPCOMING",
            "entry_currency": req.entry_currency.strip().upper(),
            "entry_fee": req.entry_fee,
            "prize_pool_gold": req.prize_pool_gold,
            "prize_pool_diamonds": req.prize_pool_diamonds,
            "max_players": req.max_players,
            "starts_at": req.starts_at,
            "ends_at": req.ends_at,
            "created_by": op["username"],
        }
    ).execute()
    return {"ok": True, "tournament": res.data[0]}


@app.post("/api/v2/operator/broadcast")
async def operator_broadcast(req: OperatorBroadcastRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    db = get_db()
    now_iso = datetime.now(timezone.utc).isoformat()
    payload = {
        "banner_text": req.banner_text.strip(),
        "min_version": req.min_version or "1.0.0",
        "kill_switches": req.kill_switches or {},
        "updated_at": now_iso,
    }
    db.table("system_config").upsert(
        {
            "config_key": "global_broadcast",
            "config_value": payload,
            "updated_by": op["username"],
            "updated_at": now_iso,
        },
        on_conflict="config_key",
    ).execute()
    return {"ok": True, "broadcast": payload}


@app.post("/api/v2/operator/promo/create")
async def operator_create_promo(req: OperatorPromoCreateRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    code_upper = req.promo_code.strip().upper()
    db = get_db()
    now_iso = datetime.now(timezone.utc).isoformat()
    payload = {
        "promo_code": code_upper,
        "reward_gold": req.reward_gold,
        "reward_xp": req.reward_xp,
        "max_uses": req.max_uses,
        "claimed_by": [],
    }
    db.table("system_config").upsert(
        {
            "config_key": f"promo:{code_upper}",
            "config_value": payload,
            "updated_by": op["username"],
            "updated_at": now_iso,
        },
        on_conflict="config_key",
    ).execute()
    return {"ok": True, "promo": payload}


@app.post("/api/v2/operator/moderation")
async def operator_moderation(req: OperatorModerationRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    target = get_player_by_username(req.target_username)
    action = req.action.strip().upper()
    updates: dict[str, Any] = {}
    if action == "BAN":
        updates["is_banned"] = True
    elif action == "UNBAN":
        updates["is_banned"] = False
    elif action == "MUTE":
        updates["is_muted"] = True
    elif action == "UNMUTE":
        updates["is_muted"] = False
    else:
        raise HTTPException(status_code=400, detail="INVALID_MODERATION_ACTION")

    db = get_db()
    db.table("players").update(updates).eq("id", target["id"]).execute()
    db.table("operator_audit_logs").insert(
        {
            "operator_username": op["username"],
            "action_type": f"MOD_{action}",
            "target_username": target["username"],
            "payload": updates,
        }
    ).execute()
    return {"ok": True, "username": target["username"], "action": action}


@app.post("/api/v2/operator/recovery/approve")
async def operator_recovery_approve(req: OperatorRecoveryApproveRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username)
    db = get_db()
    t_res = db.table("recovery_tickets").select("*").eq("ticket_id", req.ticket_id).limit(1).execute()
    if not t_res.data:
        raise HTTPException(status_code=404, detail="TICKET_NOT_FOUND")
    ticket = t_res.data[0]
    now_iso = datetime.now(timezone.utc).isoformat()

    if req.approve:
        if not req.new_password or len(req.new_password) < 6:
            raise HTTPException(status_code=400, detail="NEW_PASSWORD_REQUIRED_MIN_6")
        player = get_player_by_username(ticket["username"])
        db.table("players").update({"password_hash": hash_secret(req.new_password)}).eq("id", player["id"]).execute()
        new_status = "RESOLVED"
    else:
        new_status = "REJECTED"

    db.table("recovery_tickets").update(
        {"status": new_status, "resolved_by": op["username"], "resolved_at": now_iso}
    ).eq("ticket_id", req.ticket_id).execute()

    return {"ok": True, "ticket_id": req.ticket_id, "status": new_status}


@app.get("/api/v2/operator/players")
async def operator_list_players(operator_username: str = Query(...)) -> dict[str, Any]:
    require_operator(operator_username)
    db = get_db()
    res = (
        db.table("players")
        .select(
            "id, username, recovery_email, is_operator, is_banned, is_muted, "
            "gold_coins, diamonds, xp, elo_rating, season_xp, streak_days, "
            "presence_status, equipped_badge_id, created_at"
        )
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )
    return {"ok": True, "players": res.data or []}


@app.get("/api/v2/operator/ledger/audit")
async def operator_ledger_audit(operator_username: str = Query(...)) -> dict[str, Any]:
    require_operator(operator_username)
    db = get_db()
    d_res = db.table("diamond_ledger").select("*").order("created_at", desc=True).limit(200).execute()
    o_res = db.table("operator_audit_logs").select("*").order("created_at", desc=True).limit(200).execute()
    return {
        "ok": True,
        "diamond_ledger": d_res.data or [],
        "operator_audit_logs": o_res.data or [],
    }


@app.get("/api/v2/operator/snapshot/export")
async def operator_snapshot_export(operator_username: str = Query(...)) -> dict[str, Any]:
    op = require_operator(operator_username)
    db = get_db()
    snapshot = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "exported_by": op["username"],
        "store_catalog": db.table("store_catalog").select("*").execute().data or [],
        "badges_catalog": db.table("badges_catalog").select("*").execute().data or [],
        "system_config": db.table("system_config").select("*").execute().data or [],
        "daily_bounties": db.table("daily_bounties").select("*").execute().data or [],
    }
    return {"ok": True, "snapshot": snapshot}


@app.post("/api/v2/operator/snapshot/restore")
async def operator_snapshot_restore(req: OperatorSnapshotRestoreRequest) -> dict[str, Any]:
    op = require_operator(req.operator_username, req.operator_password)
    db = get_db()
    snap = req.snapshot

    restored_counts = {}
    if isinstance(snap.get("badges_catalog"), list) and snap["badges_catalog"]:
        db.table("badges_catalog").upsert(snap["badges_catalog"], on_conflict="badge_id").execute()
        restored_counts["badges_catalog"] = len(snap["badges_catalog"])
    if isinstance(snap.get("store_catalog"), list) and snap["store_catalog"]:
        db.table("store_catalog").upsert(snap["store_catalog"], on_conflict="game_id").execute()
        restored_counts["store_catalog"] = len(snap["store_catalog"])
    if isinstance(snap.get("system_config"), list) and snap["system_config"]:
        db.table("system_config").upsert(snap["system_config"], on_conflict="config_key").execute()
        restored_counts["system_config"] = len(snap["system_config"])
    if isinstance(snap.get("daily_bounties"), list) and snap["daily_bounties"]:
        db.table("daily_bounties").upsert(snap["daily_bounties"], on_conflict="bounty_id").execute()
        restored_counts["daily_bounties"] = len(snap["daily_bounties"])

    db.table("operator_audit_logs").insert(
        {
            "operator_username": op["username"],
            "action_type": "SNAPSHOT_RESTORE",
            "payload": restored_counts,
        }
    ).execute()
    return {"ok": True, "restored": restored_counts}


# FLET 1.1.4 WEB APP MOUNT (WITH PROPER LIFESPAN & ERROR CAPTURE)
# ============================================================================

def mount_flet_ui() -> None:
    try:
        from contextlib import asynccontextmanager
        import flet.fastapi as flet_fastapi
        from qdot_os_shell import main as qdot_flet_main

        flet_subapp = flet_fastapi.app(qdot_flet_main, assets_dir="assets")
        orig_lifespan = app.router.lifespan_context

        @asynccontextmanager
        async def combined_lifespan(main_app):
            async with flet_fastapi.anum_manager() if hasattr(flet_fastapi, "anum_manager") else _noop_ctx():
                if hasattr(flet_subapp, "router") and getattr(flet_subapp.router, "lifespan_context", None):
                    async with flet_subapp.router.lifespan_context(flet_subapp):
                        async with orig_lifespan(main_app):
                            yield
                else:
                    async with orig_lifespan(main_app):
                        yield

        app.router.lifespan_context = combined_lifespan
        app.mount("/", flet_subapp)
    except Exception as exc:
        err_text = f"{type(exc).__name__}: {exc}"
        from fastapi.responses import JSONResponse

        @app.get("/")
        async def _flet_mount_status():
            return JSONResponse({"ok": False, "ui_mount_error": err_text})


from contextlib import asynccontextmanager as _acm

@_acm
async def _noop_ctx():
    yield


try:
    import flet.fastapi as _ff
    import qdot_heist_intro as _intro_mod
    app.mount("/intro", _ff.app(_intro_mod.main))
except Exception as _e:
    print("Intro mount error:", _e)

try:
    import flet.fastapi as _ff2
    import jord_ramond_game as _obt_mod
    app.mount("/obt", _ff2.app(_obt_mod.main))
except Exception as _e2:
    print("OBT mount error:", _e2)

mount_flet_ui()

if __name__ == "__main__":
    uvicorn.run("qdot_cloud_nexus:app", host="0.0.0.0", port=PORT, reload=False)


try:
    import flet.fastapi as _ff
    import qdot_heist_intro as _intro_mod
    app.mount("/intro", _ff.app(_intro_mod.main))
except Exception as _e:
    print("Intro preview mount error:", _e)
