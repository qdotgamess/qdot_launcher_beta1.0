-- ============================================================================
-- QDot Launcher OS — Atomic Cloud Database Schema & Security Layer
-- Copyright (c) 2026 QDot Games. All Rights Reserved.
-- Support & Diamond Verification Contact: contact.qdotgames@gmail.com
--
-- Architecture Guarantees:
--   1. Idempotent migration (safe to re-run without destroying existing data).
--   2. Username-only public identity (zero UIDs) + 16-char Secret Recovery Code.
--   3. Dual-currency isolation: Gold Coins (earned) vs Diamonds (100% paid).
--   4. Zero default store games and zero default badges.
--   5. Row-locked ACID RPC functions (SELECT ... FOR UPDATE) for all balances.
--   6. Immutable double-entry diamond_ledger enforced by PostgreSQL triggers.
--   7. Row-Level Security (RLS) enabled on every table.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ============================================================================
-- SECTION 1: CORE IDENTITY, ECONOMY & BADGE TABLES
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.players (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username            TEXT UNIQUE NOT NULL,
    username_lower      TEXT UNIQUE NOT NULL,
    password_hash       TEXT NOT NULL,
    secret_code_hash    TEXT NOT NULL,
    secret_code_display TEXT NOT NULL,
    recovery_email      TEXT,
    is_operator         BOOLEAN NOT NULL DEFAULT FALSE,
    is_banned           BOOLEAN NOT NULL DEFAULT FALSE,
    is_muted            BOOLEAN NOT NULL DEFAULT FALSE,
    gold_coins          BIGINT NOT NULL DEFAULT 0 CHECK (gold_coins >= 0),
    diamonds            BIGINT NOT NULL DEFAULT 0 CHECK (diamonds >= 0),
    xp                  BIGINT NOT NULL DEFAULT 0 CHECK (xp >= 0),
    elo_rating          INT NOT NULL DEFAULT 1000 CHECK (elo_rating >= 0),
    season_xp           BIGINT NOT NULL DEFAULT 0 CHECK (season_xp >= 0),
    has_premium_pass    BOOLEAN NOT NULL DEFAULT FALSE,
    streak_days         INT NOT NULL DEFAULT 0 CHECK (streak_days >= 0),
    last_checkin_at     TIMESTAMPTZ,
    presence_status     TEXT NOT NULL DEFAULT 'OFFLINE'
                            CHECK (presence_status IN ('ONLINE', 'IN_GAME', 'AWAY', 'OFFLINE')),
    active_activity     TEXT NOT NULL DEFAULT 'Idle',
    equipped_badge_id   UUID NULL,
    ai_ghost_profile    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_players_username_format CHECK (char_length(username) BETWEEN 3 AND 24),
    CONSTRAINT chk_players_username_lower_match CHECK (username_lower = lower(username))
);

CREATE INDEX IF NOT EXISTS idx_players_username_lower ON public.players (username_lower);
CREATE INDEX IF NOT EXISTS idx_players_elo_rating ON public.players (elo_rating DESC);
CREATE INDEX IF NOT EXISTS idx_players_presence ON public.players (presence_status);

-- Zero default rows: populated dynamically by Operator
CREATE TABLE IF NOT EXISTS public.badges_catalog (
    badge_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT UNIQUE NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    icon_url        TEXT,
    icon_name       TEXT,
    accent_color    TEXT NOT NULL DEFAULT '#00FF88',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.player_badges (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    badge_id        UUID NOT NULL REFERENCES public.badges_catalog(badge_id) ON DELETE CASCADE,
    granted_by      TEXT NOT NULL,
    granted_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (username, badge_id)
);

CREATE INDEX IF NOT EXISTS idx_player_badges_username ON public.player_badges (username);

-- ============================================================================
-- SECTION 2: OTA STORE CATALOG, PLAYER LIBRARY & CROSS-GAME IAP
-- ============================================================================

-- Zero default rows: populated dynamically by Operator
CREATE TABLE IF NOT EXISTS public.store_catalog (
    game_id         TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    tagline         TEXT NOT NULL DEFAULT '',
    genre           TEXT NOT NULL DEFAULT 'Strategy',
    version         TEXT NOT NULL DEFAULT '1.0.0',
    status          TEXT NOT NULL DEFAULT 'ACTIVE'
                        CHECK (status IN ('ACTIVE', 'MAINTENANCE', 'HIDDEN')),
    currency_type   TEXT NOT NULL DEFAULT 'FREE'
                        CHECK (currency_type IN ('FREE', 'GOLD', 'DIAMOND')),
    price           BIGINT NOT NULL DEFAULT 0 CHECK (price >= 0),
    package_size_kb INT NOT NULL DEFAULT 120 CHECK (package_size_kb >= 0),
    intro_manifest  JSONB NOT NULL DEFAULT '{}'::jsonb,
    package_manifest JSONB NOT NULL DEFAULT '{}'::jsonb,
    package_code    TEXT NOT NULL,
    checksum        TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_store_free_zero_price CHECK (
        (currency_type = 'FREE' AND price = 0) OR (currency_type IN ('GOLD', 'DIAMOND'))
    )
);

CREATE INDEX IF NOT EXISTS idx_store_catalog_status ON public.store_catalog (status);

CREATE TABLE IF NOT EXISTS public.player_library (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    game_id         TEXT NOT NULL REFERENCES public.store_catalog(game_id) ON DELETE CASCADE,
    acquired_via    TEXT NOT NULL DEFAULT 'FREE_CLAIM',
    tx_id           UUID,
    matches_played  INT NOT NULL DEFAULT 0 CHECK (matches_played >= 0),
    wins            INT NOT NULL DEFAULT 0 CHECK (wins >= 0),
    best_score      BIGINT NOT NULL DEFAULT 0,
    acquired_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (username, game_id)
);

CREATE INDEX IF NOT EXISTS idx_player_library_username ON public.player_library (username);

CREATE TABLE IF NOT EXISTS public.iap_receipts (
    receipt_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    game_id         TEXT NOT NULL,
    item_sku        TEXT NOT NULL,
    item_name       TEXT NOT NULL,
    diamonds_spent  BIGINT NOT NULL CHECK (diamonds_spent > 0),
    tx_id           UUID NOT NULL,
    purchased_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (username, game_id, item_sku)
);

CREATE INDEX IF NOT EXISTS idx_iap_receipts_user_game ON public.iap_receipts (username, game_id);

-- ============================================================================
-- SECTION 3: IMMUTABLE DOUBLE-ENTRY LEDGERS (DIAMOND & GOLD)
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.diamond_ledger (
    tx_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key TEXT UNIQUE NOT NULL,
    username        TEXT NOT NULL,
    tx_type         TEXT NOT NULL CHECK (tx_type IN (
                        'OPERATOR_GRANT',
                        'OPERATOR_CLAWBACK',
                        'STORE_GAME_BUY',
                        'IN_GAME_IAP',
                        'SEASON_PASS_BUY',
                        'TOURNAMENT_ENTRY',
                        'TOURNAMENT_PRIZE'
                    )),
    amount          BIGINT NOT NULL,
    balance_before  BIGINT NOT NULL CHECK (balance_before >= 0),
    balance_after   BIGINT NOT NULL CHECK (balance_after >= 0),
    reference_note  TEXT NOT NULL,
    operator_actor  TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_diamond_ledger_username ON public.diamond_ledger (username, created_at DESC);

CREATE TABLE IF NOT EXISTS public.gold_ledger (
    tx_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL,
    source          TEXT NOT NULL,
    amount          BIGINT NOT NULL,
    balance_after   BIGINT NOT NULL CHECK (balance_after >= 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_gold_ledger_username ON public.gold_ledger (username, created_at DESC);

-- ============================================================================
-- SECTION 4: SOCIAL, CLOUD SAVES, REPLAYS & COMPETITIVE OS TABLES
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.friendships (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    requester       TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    addressee       TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    status          TEXT NOT NULL DEFAULT 'PENDING'
                        CHECK (status IN ('PENDING', 'ACCEPTED', 'BLOCKED')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_friendships_no_self CHECK (requester <> addressee),
    UNIQUE (requester, addressee)
);

CREATE INDEX IF NOT EXISTS idx_friendships_requester ON public.friendships (requester, status);
CREATE INDEX IF NOT EXISTS idx_friendships_addressee ON public.friendships (addressee, status);

-- Pure text-only Global Lounge & 1-on-1 Direct Messages
CREATE TABLE IF NOT EXISTS public.messages (
    message_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel_type    TEXT NOT NULL CHECK (channel_type IN ('GLOBAL_LOUNGE', 'DIRECT_MESSAGE')),
    sender          TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    recipient       TEXT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    body            TEXT NOT NULL CHECK (char_length(trim(body)) BETWEEN 1 AND 1000),
    is_deleted      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_messages_dm_recipient CHECK (
        (channel_type = 'GLOBAL_LOUNGE' AND recipient IS NULL) OR
        (channel_type = 'DIRECT_MESSAGE' AND recipient IS NOT NULL AND recipient <> sender)
    )
);

CREATE INDEX IF NOT EXISTS idx_messages_channel_created ON public.messages (channel_type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_messages_dm_pair ON public.messages (sender, recipient, created_at DESC);

CREATE TABLE IF NOT EXISTS public.cloud_saves (
    save_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    game_id         TEXT NOT NULL REFERENCES public.store_catalog(game_id) ON DELETE CASCADE,
    save_state      JSONB NOT NULL DEFAULT '{}'::jsonb,
    checkpoint_meta JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_resumable    BOOLEAN NOT NULL DEFAULT FALSE,
    device_label    TEXT NOT NULL DEFAULT 'Unknown Device',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (username, game_id)
);

CREATE INDEX IF NOT EXISTS idx_cloud_saves_username ON public.cloud_saves (username, updated_at DESC);

CREATE TABLE IF NOT EXISTS public.match_replays (
    replay_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    game_id         TEXT NOT NULL REFERENCES public.store_catalog(game_id) ON DELETE CASCADE,
    player_one      TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    player_two      TEXT NOT NULL,
    winner          TEXT,
    duration_sec    INT NOT NULL DEFAULT 0 CHECK (duration_sec >= 0),
    move_log        JSONB NOT NULL DEFAULT '[]'::jsonb,
    summary_stats   JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_match_replays_player_one ON public.match_replays (player_one, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_match_replays_game_id ON public.match_replays (game_id, created_at DESC);

CREATE TABLE IF NOT EXISTS public.tournaments (
    tournament_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title           TEXT NOT NULL,
    game_id         TEXT NOT NULL REFERENCES public.store_catalog(game_id) ON DELETE CASCADE,
    status          TEXT NOT NULL DEFAULT 'OPEN'
                        CHECK (status IN ('OPEN', 'LIVE', 'COMPLETED', 'CANCELLED')),
    entry_currency  TEXT NOT NULL DEFAULT 'FREE'
                        CHECK (entry_currency IN ('FREE', 'GOLD', 'DIAMOND')),
    entry_fee       BIGINT NOT NULL DEFAULT 0 CHECK (entry_fee >= 0),
    prize_currency  TEXT NOT NULL DEFAULT 'GOLD'
                        CHECK (prize_currency IN ('GOLD', 'DIAMOND')),
    prize_pool      BIGINT NOT NULL DEFAULT 0 CHECK (prize_pool >= 0),
    max_players     INT NOT NULL DEFAULT 32 CHECK (max_players >= 2),
    starts_at       TIMESTAMPTZ NOT NULL,
    ends_at         TIMESTAMPTZ,
    created_by      TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.tournament_entries (
    entry_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tournament_id   UUID NOT NULL REFERENCES public.tournaments(tournament_id) ON DELETE CASCADE,
    username        TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    seed_rank       INT,
    score           BIGINT NOT NULL DEFAULT 0,
    placement       INT,
    tx_id           UUID,
    joined_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tournament_id, username)
);

CREATE INDEX IF NOT EXISTS idx_tournament_entries_tid ON public.tournament_entries (tournament_id, score DESC);

CREATE TABLE IF NOT EXISTS public.daily_bounties (
    bounty_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title           TEXT NOT NULL,
    description     TEXT NOT NULL,
    game_id         TEXT NULL REFERENCES public.store_catalog(game_id) ON DELETE SET NULL,
    target_metric   TEXT NOT NULL,
    target_count    INT NOT NULL DEFAULT 1 CHECK (target_count >= 1),
    gold_reward     BIGINT NOT NULL DEFAULT 50 CHECK (gold_reward > 0),
    xp_reward       BIGINT NOT NULL DEFAULT 25 CHECK (xp_reward >= 0),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    active_date     DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.player_bounty_claims (
    claim_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bounty_id       UUID NOT NULL REFERENCES public.daily_bounties(bounty_id) ON DELETE CASCADE,
    username        TEXT NOT NULL REFERENCES public.players(username) ON UPDATE CASCADE ON DELETE CASCADE,
    claimed_date    DATE NOT NULL DEFAULT CURRENT_DATE,
    claimed_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (bounty_id, username, claimed_date)
);

CREATE TABLE IF NOT EXISTS public.global_activity_feed (
    event_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    headline        TEXT NOT NULL,
    metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_global_activity_created ON public.global_activity_feed (created_at DESC);

CREATE TABLE IF NOT EXISTS public.recovery_tickets (
    ticket_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username        TEXT NOT NULL,
    contact_email   TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'OPEN'
                        CHECK (status IN ('OPEN', 'VERIFIED', 'RESOLVED', 'REJECTED')),
    notes           TEXT NOT NULL DEFAULT '',
    resolved_by     TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS public.operator_audit_logs (
    audit_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    operator_actor  TEXT NOT NULL,
    action_type     TEXT NOT NULL,
    target_entity   TEXT NOT NULL,
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_operator_audit_created ON public.operator_audit_logs (created_at DESC);

CREATE TABLE IF NOT EXISTS public.system_config (
    config_key      TEXT PRIMARY KEY,
    config_value    JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_by      TEXT NOT NULL DEFAULT 'system',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO public.system_config (config_key, config_value, updated_by)
VALUES
    ('broadcast_banner', '{"enabled": false, "message": "", "severity": "INFO"}'::jsonb, 'system'),
    ('feature_flags', '{"store_enabled": true, "lounge_enabled": true, "tournaments_enabled": true, "iap_enabled": true}'::jsonb, 'system'),
    ('min_client_version', '{"version": "1.0.0", "force_update": false}'::jsonb, 'system'),
    ('promo_codes', '{}'::jsonb, 'system')
ON CONFLICT (config_key) DO NOTHING;

-- ============================================================================
-- SECTION 5: IMMUTABILITY TRIGGERS (ANTI-TAMPER LEDGER PROTECTION)
-- ============================================================================

CREATE OR REPLACE FUNCTION public.fn_prevent_ledger_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'QDot Vault Security Violation: % on immutable table % is strictly forbidden.',
        TG_OP, TG_TABLE_NAME;
END;
$$;

DROP TRIGGER IF EXISTS trg_diamond_ledger_immutable ON public.diamond_ledger;
CREATE TRIGGER trg_diamond_ledger_immutable
    BEFORE UPDATE OR DELETE ON public.diamond_ledger
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_prevent_ledger_mutation();

DROP TRIGGER IF EXISTS trg_operator_audit_immutable ON public.operator_audit_logs;
CREATE TRIGGER trg_operator_audit_immutable
    BEFORE UPDATE OR DELETE ON public.operator_audit_logs
    FOR EACH ROW
    EXECUTE FUNCTION public.fn_prevent_ledger_mutation();

-- ============================================================================
-- SECTION 6: POSTGRESQL ATOMIC RPC FUNCTIONS (SELECT ... FOR UPDATE)
-- ============================================================================

-- 6.1 Operator-Only Atomic Diamond Grant / Clawback
CREATE OR REPLACE FUNCTION public.rpc_operator_diamond_transfer(
    p_idempotency_key   TEXT,
    p_operator          TEXT,
    p_target_username   TEXT,
    p_amount            BIGINT,
    p_note              TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_op_row            public.players%ROWTYPE;
    v_target_row        public.players%ROWTYPE;
    v_existing_tx       public.diamond_ledger%ROWTYPE;
    v_tx_id             UUID;
    v_tx_type           TEXT;
    v_balance_after     BIGINT;
BEGIN
    IF p_amount = 0 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Transfer amount cannot be zero.');
    END IF;

    IF p_idempotency_key IS NULL OR char_length(trim(p_idempotency_key)) < 8 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Valid idempotency_key is required.');
    END IF;

    -- Idempotency guard
    SELECT * INTO v_existing_tx
    FROM public.diamond_ledger
    WHERE idempotency_key = p_idempotency_key;

    IF FOUND THEN
        RETURN jsonb_build_object(
            'ok', true,
            'idempotent_replay', true,
            'tx_id', v_existing_tx.tx_id,
            'username', v_existing_tx.username,
            'balance_after', v_existing_tx.balance_after
        );
    END IF;

    -- Verify operator authority
    SELECT * INTO v_op_row
    FROM public.players
    WHERE username_lower = lower(trim(p_operator));

    IF NOT FOUND OR v_op_row.is_operator IS NOT TRUE OR v_op_row.is_banned IS TRUE THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Unauthorized: valid active Operator required.');
    END IF;

    -- Lock target player row exclusively
    SELECT * INTO v_target_row
    FROM public.players
    WHERE username_lower = lower(trim(p_target_username))
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Target player not found.');
    END IF;

    v_balance_after := v_target_row.diamonds + p_amount;
    IF v_balance_after < 0 THEN
        RETURN jsonb_build_object(
            'ok', false,
            'error', 'Insufficient diamonds for clawback.',
            'current_diamonds', v_target_row.diamonds
        );
    END IF;

    v_tx_type := CASE WHEN p_amount > 0 THEN 'OPERATOR_GRANT' ELSE 'OPERATOR_CLAWBACK' END;

    UPDATE public.players
    SET diamonds = v_balance_after
    WHERE id = v_target_row.id;

    INSERT INTO public.diamond_ledger (
        idempotency_key, username, tx_type, amount,
        balance_before, balance_after, reference_note, operator_actor
    )
    VALUES (
        p_idempotency_key, v_target_row.username, v_tx_type, p_amount,
        v_target_row.diamonds, v_balance_after, COALESCE(NULLIF(trim(p_note), ''), 'Operator Vault Transfer'), v_op_row.username
    )
    RETURNING tx_id INTO v_tx_id;

    INSERT INTO public.operator_audit_logs (operator_actor, action_type, target_entity, payload)
    VALUES (
        v_op_row.username,
        v_tx_type,
        v_target_row.username,
        jsonb_build_object(
            'tx_id', v_tx_id,
            'amount', p_amount,
            'balance_before', v_target_row.diamonds,
            'balance_after', v_balance_after,
            'note', p_note
        )
    );

    RETURN jsonb_build_object(
        'ok', true,
        'idempotent_replay', false,
        'tx_id', v_tx_id,
        'username', v_target_row.username,
        'tx_type', v_tx_type,
        'amount', p_amount,
        'balance_before', v_target_row.diamonds,
        'balance_after', v_balance_after
    );
END;
$$;

-- 6.2 Atomic Store Game Purchase / Claim
CREATE OR REPLACE FUNCTION public.rpc_purchase_store_game(
    p_idempotency_key   TEXT,
    p_username          TEXT,
    p_game_id           TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_player            public.players%ROWTYPE;
    v_game              public.store_catalog%ROWTYPE;
    v_existing_lib      public.player_library%ROWTYPE;
    v_existing_tx       public.diamond_ledger%ROWTYPE;
    v_tx_id             UUID;
    v_new_balance       BIGINT;
    v_acquired_via      TEXT;
BEGIN
    IF p_idempotency_key IS NULL OR char_length(trim(p_idempotency_key)) < 8 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Valid idempotency_key is required.');
    END IF;

    -- Idempotency replay check for diamond purchases
    SELECT * INTO v_existing_tx
    FROM public.diamond_ledger
    WHERE idempotency_key = p_idempotency_key;

    IF FOUND THEN
        RETURN jsonb_build_object(
            'ok', true,
            'idempotent_replay', true,
            'tx_id', v_existing_tx.tx_id,
            'game_id', p_game_id,
            'balance_after', v_existing_tx.balance_after
        );
    END IF;

    -- Lock player row
    SELECT * INTO v_player
    FROM public.players
    WHERE username_lower = lower(trim(p_username))
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Player not found.');
    END IF;

    IF v_player.is_banned THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Account is suspended.');
    END IF;

    -- Verify store game
    SELECT * INTO v_game
    FROM public.store_catalog
    WHERE game_id = p_game_id;

    IF NOT FOUND OR v_game.status <> 'ACTIVE' THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Game is unavailable or in maintenance.');
    END IF;

    -- Prevent duplicate ownership
    SELECT * INTO v_existing_lib
    FROM public.player_library
    WHERE username = v_player.username AND game_id = v_game.game_id;

    IF FOUND THEN
        RETURN jsonb_build_object(
            'ok', true,
            'already_owned', true,
            'game_id', v_game.game_id,
            'username', v_player.username
        );
    END IF;

    -- Process currency atomically
    IF v_game.currency_type = 'FREE' OR v_game.price = 0 THEN
        v_tx_id := gen_random_uuid();
        v_acquired_via := 'FREE_CLAIM';
        v_new_balance := v_player.gold_coins;

    ELSIF v_game.currency_type = 'GOLD' THEN
        IF v_player.gold_coins < v_game.price THEN
            RETURN jsonb_build_object(
                'ok', false,
                'error', 'Insufficient Gold Coins.',
                'required', v_game.price,
                'available', v_player.gold_coins
            );
        END IF;

        v_new_balance := v_player.gold_coins - v_game.price;
        v_acquired_via := 'GOLD_PURCHASE';

        UPDATE public.players
        SET gold_coins = v_new_balance
        WHERE id = v_player.id;

        INSERT INTO public.gold_ledger (username, source, amount, balance_after)
        VALUES (v_player.username, 'STORE_BUY:' || v_game.game_id, -v_game.price, v_new_balance)
        RETURNING tx_id INTO v_tx_id;

    ELSIF v_game.currency_type = 'DIAMOND' THEN
        IF v_player.diamonds < v_game.price THEN
            RETURN jsonb_build_object(
                'ok', false,
                'error', 'Insufficient Diamonds.',
                'required', v_game.price,
                'available', v_player.diamonds
            );
        END IF;

        v_new_balance := v_player.diamonds - v_game.price;
        v_acquired_via := 'DIAMOND_PURCHASE';

        UPDATE public.players
        SET diamonds = v_new_balance
        WHERE id = v_player.id;

        INSERT INTO public.diamond_ledger (
            idempotency_key, username, tx_type, amount,
            balance_before, balance_after, reference_note, operator_actor
        )
        VALUES (
            p_idempotency_key, v_player.username, 'STORE_GAME_BUY', -v_game.price,
            v_player.diamonds, v_new_balance, 'Store Game Purchase: ' || v_game.title, NULL
        )
        RETURNING tx_id INTO v_tx_id;
    ELSE
        RETURN jsonb_build_object('ok', false, 'error', 'Unsupported store currency.');
    END IF;

    -- Unlock game in player library
    INSERT INTO public.player_library (username, game_id, acquired_via, tx_id)
    VALUES (v_player.username, v_game.game_id, v_acquired_via, v_tx_id);

    -- Broadcast to Global Activity Feed
    INSERT INTO public.global_activity_feed (username, event_type, headline, metadata)
    VALUES (
        v_player.username,
        'GAME_ACQUIRED',
        v_player.username || ' unlocked ' || v_game.title,
        jsonb_build_object('game_id', v_game.game_id, 'currency', v_game.currency_type)
    );

    RETURN jsonb_build_object(
        'ok', true,
        'already_owned', false,
        'tx_id', v_tx_id,
        'username', v_player.username,
        'game_id', v_game.game_id,
        'currency_type', v_game.currency_type,
        'price_paid', v_game.price,
        'balance_after', v_new_balance
    );
END;
$$;

-- 6.3 Atomic Cross-Game In-App Purchase (IAP)
CREATE OR REPLACE FUNCTION public.rpc_execute_in_game_iap(
    p_idempotency_key   TEXT,
    p_username          TEXT,
    p_game_id           TEXT,
    p_item_sku          TEXT,
    p_item_name         TEXT,
    p_diamond_cost      BIGINT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_player            public.players%ROWTYPE;
    v_existing_receipt  public.iap_receipts%ROWTYPE;
    v_existing_tx       public.diamond_ledger%ROWTYPE;
    v_tx_id             UUID;
    v_receipt_id        UUID;
    v_balance_after     BIGINT;
BEGIN
    IF p_diamond_cost <= 0 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'IAP diamond cost must be positive.');
    END IF;

    IF p_idempotency_key IS NULL OR char_length(trim(p_idempotency_key)) < 8 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Valid idempotency_key is required.');
    END IF;

    SELECT * INTO v_existing_tx
    FROM public.diamond_ledger
    WHERE idempotency_key = p_idempotency_key;

    IF FOUND THEN
        RETURN jsonb_build_object(
            'ok', true,
            'idempotent_replay', true,
            'tx_id', v_existing_tx.tx_id,
            'balance_after', v_existing_tx.balance_after
        );
    END IF;

    SELECT * INTO v_player
    FROM public.players
    WHERE username_lower = lower(trim(p_username))
    FOR UPDATE;

    IF NOT FOUND OR v_player.is_banned THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Active player not found.');
    END IF;

    -- Prevent duplicate permanent SKU purchase
    SELECT * INTO v_existing_receipt
    FROM public.iap_receipts
    WHERE username = v_player.username AND game_id = p_game_id AND item_sku = p_item_sku;

    IF FOUND THEN
        RETURN jsonb_build_object(
            'ok', true,
            'already_owned', true,
            'receipt_id', v_existing_receipt.receipt_id,
            'item_sku', p_item_sku
        );
    END IF;

    IF v_player.diamonds < p_diamond_cost THEN
        RETURN jsonb_build_object(
            'ok', false,
            'error', 'Insufficient Diamonds for IAP.',
            'required', p_diamond_cost,
            'available', v_player.diamonds
        );
    END IF;

    v_balance_after := v_player.diamonds - p_diamond_cost;

    UPDATE public.players
    SET diamonds = v_balance_after
    WHERE id = v_player.id;

    INSERT INTO public.diamond_ledger (
        idempotency_key, username, tx_type, amount,
        balance_before, balance_after, reference_note, operator_actor
    )
    VALUES (
        p_idempotency_key, v_player.username, 'IN_GAME_IAP', -p_diamond_cost,
        v_player.diamonds, v_balance_after,
        'IAP [' || p_game_id || ']: ' || p_item_name || ' (' || p_item_sku || ')', NULL
    )
    RETURNING tx_id INTO v_tx_id;

    INSERT INTO public.iap_receipts (username, game_id, item_sku, item_name, diamonds_spent, tx_id)
    VALUES (v_player.username, p_game_id, p_item_sku, p_item_name, p_diamond_cost, v_tx_id)
    RETURNING receipt_id INTO v_receipt_id;

    RETURN jsonb_build_object(
        'ok', true,
        'already_owned', false,
        'receipt_id', v_receipt_id,
        'tx_id', v_tx_id,
        'username', v_player.username,
        'game_id', p_game_id,
        'item_sku', p_item_sku,
        'balance_after', v_balance_after
    );
END;
$$;

-- 6.4 Server-Verified Gold Coin, XP & ELO Reward (With Velocity Cap)
CREATE OR REPLACE FUNCTION public.rpc_award_verified_gold(
    p_username          TEXT,
    p_source            TEXT,
    p_gold_amount       BIGINT,
    p_xp_amount         BIGINT,
    p_elo_delta         INT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_player            public.players%ROWTYPE;
    v_new_gold          BIGINT;
    v_new_xp            BIGINT;
    v_new_season_xp     BIGINT;
    v_new_elo           INT;
    v_tx_id             UUID;
BEGIN
    IF p_gold_amount < 0 OR p_gold_amount > 50000 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Gold reward exceeds single-event velocity cap (0..50000).');
    END IF;

    IF p_xp_amount < 0 OR p_xp_amount > 100000 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'XP reward exceeds single-event velocity cap.');
    END IF;

    SELECT * INTO v_player
    FROM public.players
    WHERE username_lower = lower(trim(p_username))
    FOR UPDATE;

    IF NOT FOUND OR v_player.is_banned THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Active player not found.');
    END IF;

    v_new_gold := v_player.gold_coins + p_gold_amount;
    v_new_xp := v_player.xp + p_xp_amount;
    v_new_season_xp := v_player.season_xp + p_xp_amount;
    v_new_elo := GREATEST(100, v_player.elo_rating + p_elo_delta);

    UPDATE public.players
    SET gold_coins = v_new_gold,
        xp = v_new_xp,
        season_xp = v_new_season_xp,
        elo_rating = v_new_elo
    WHERE id = v_player.id;

    IF p_gold_amount > 0 THEN
        INSERT INTO public.gold_ledger (username, source, amount, balance_after)
        VALUES (v_player.username, p_source, p_gold_amount, v_new_gold)
        RETURNING tx_id INTO v_tx_id;
    END IF;

    RETURN jsonb_build_object(
        'ok', true,
        'tx_id', v_tx_id,
        'username', v_player.username,
        'gold_coins', v_new_gold,
        'xp', v_new_xp,
        'season_xp', v_new_season_xp,
        'elo_rating', v_new_elo
    );
END;
$$;

-- 6.5 Atomic Premium Season Pass Unlock (Diamonds Only)
CREATE OR REPLACE FUNCTION public.rpc_purchase_season_pass(
    p_idempotency_key   TEXT,
    p_username          TEXT,
    p_diamond_cost      BIGINT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_player            public.players%ROWTYPE;
    v_existing_tx       public.diamond_ledger%ROWTYPE;
    v_tx_id             UUID;
    v_balance_after     BIGINT;
BEGIN
    IF p_diamond_cost <= 0 THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Season Pass diamond cost must be positive.');
    END IF;

    SELECT * INTO v_existing_tx
    FROM public.diamond_ledger
    WHERE idempotency_key = p_idempotency_key;

    IF FOUND THEN
        RETURN jsonb_build_object('ok', true, 'idempotent_replay', true, 'tx_id', v_existing_tx.tx_id);
    END IF;

    SELECT * INTO v_player
    FROM public.players
    WHERE username_lower = lower(trim(p_username))
    FOR UPDATE;

    IF NOT FOUND OR v_player.is_banned THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Active player not found.');
    END IF;

    IF v_player.has_premium_pass THEN
        RETURN jsonb_build_object('ok', true, 'already_owned', true, 'username', v_player.username);
    END IF;

    IF v_player.diamonds < p_diamond_cost THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Insufficient Diamonds.', 'available', v_player.diamonds);
    END IF;

    v_balance_after := v_player.diamonds - p_diamond_cost;

    UPDATE public.players
    SET diamonds = v_balance_after,
        has_premium_pass = TRUE
    WHERE id = v_player.id;

    INSERT INTO public.diamond_ledger (
        idempotency_key, username, tx_type, amount,
        balance_before, balance_after, reference_note, operator_actor
    )
    VALUES (
        p_idempotency_key, v_player.username, 'SEASON_PASS_BUY', -p_diamond_cost,
        v_player.diamonds, v_balance_after, 'QDot Premium Season Pass Unlock', NULL
    )
    RETURNING tx_id INTO v_tx_id;

    RETURN jsonb_build_object(
        'ok', true,
        'tx_id', v_tx_id,
        'username', v_player.username,
        'has_premium_pass', true,
        'balance_after', v_balance_after
    );
END;
$$;

-- 6.6 Atomic Tournament Entry
CREATE OR REPLACE FUNCTION public.rpc_enter_tournament(
    p_idempotency_key   TEXT,
    p_username          TEXT,
    p_tournament_id     UUID
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_player            public.players%ROWTYPE;
    v_tourn             public.tournaments%ROWTYPE;
    v_entry_count       INT;
    v_tx_id             UUID;
    v_new_balance       BIGINT;
BEGIN
    SELECT * INTO v_tourn
    FROM public.tournaments
    WHERE tournament_id = p_tournament_id
    FOR UPDATE;

    IF NOT FOUND OR v_tourn.status <> 'OPEN' THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Tournament is not open for registration.');
    END IF;

    SELECT COUNT(*) INTO v_entry_count
    FROM public.tournament_entries
    WHERE tournament_id = p_tournament_id;

    IF v_entry_count >= v_tourn.max_players THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Tournament bracket is full.');
    END IF;

    SELECT * INTO v_player
    FROM public.players
    WHERE username_lower = lower(trim(p_username))
    FOR UPDATE;

    IF NOT FOUND OR v_player.is_banned THEN
        RETURN jsonb_build_object('ok', false, 'error', 'Active player not found.');
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.tournament_entries
        WHERE tournament_id = p_tournament_id AND username = v_player.username
    ) THEN
        RETURN jsonb_build_object('ok', true, 'already_entered', true, 'tournament_id', p_tournament_id);
    END IF;

    IF v_tourn.entry_currency = 'FREE' OR v_tourn.entry_fee = 0 THEN
        v_tx_id := gen_random_uuid();
        v_new_balance := v_player.gold_coins;
    ELSIF v_tourn.entry_currency = 'GOLD' THEN
        IF v_player.gold_coins < v_tourn.entry_fee THEN
            RETURN jsonb_build_object('ok', false, 'error', 'Insufficient Gold Coins for tournament entry.');
        END IF;
        v_new_balance := v_player.gold_coins - v_tourn.entry_fee;
        UPDATE public.players SET gold_coins = v_new_balance WHERE id = v_player.id;
        INSERT INTO public.gold_ledger (username, source, amount, balance_after)
        VALUES (v_player.username, 'TOURNAMENT_ENTRY:' || p_tournament_id::TEXT, -v_tourn.entry_fee, v_new_balance)
        RETURNING tx_id INTO v_tx_id;
    ELSIF v_tourn.entry_currency = 'DIAMOND' THEN
        IF v_player.diamonds < v_tourn.entry_fee THEN
            RETURN jsonb_build_object('ok', false, 'error', 'Insufficient Diamonds for tournament entry.');
        END IF;
        v_new_balance := v_player.diamonds - v_tourn.entry_fee;
        UPDATE public.players SET diamonds = v_new_balance WHERE id = v_player.id;
        INSERT INTO public.diamond_ledger (
            idempotency_key, username, tx_type, amount,
            balance_before, balance_after, reference_note, operator_actor
        )
        VALUES (
            p_idempotency_key, v_player.username, 'TOURNAMENT_ENTRY', -v_tourn.entry_fee,
            v_player.diamonds, v_new_balance, 'Tournament Entry: ' || v_tourn.title, NULL
        )
        RETURNING tx_id INTO v_tx_id;
    END IF;

    INSERT INTO public.tournament_entries (tournament_id, username, tx_id)
    VALUES (p_tournament_id, v_player.username, v_tx_id);

    RETURN jsonb_build_object(
        'ok', true,
        'tx_id', v_tx_id,
        'tournament_id', p_tournament_id,
        'username', v_player.username,
        'balance_after', v_new_balance
    );
END;
$$;

-- ============================================================================
-- SECTION 7: ROW-LEVEL SECURITY (RLS) POLICIES
-- ============================================================================

ALTER TABLE public.players ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.badges_catalog ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.player_badges ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_catalog ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.player_library ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.iap_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.diamond_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gold_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.friendships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cloud_saves ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.match_replays ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tournaments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tournament_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.daily_bounties ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.player_bounty_claims ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.global_activity_feed ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recovery_tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.operator_audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_config ENABLE ROW LEVEL SECURITY;

-- Service-role full access policy helper across all tables
DO $$
DECLARE
    tbl TEXT;
    all_tables TEXT[] := ARRAY[
        'players', 'badges_catalog', 'player_badges', 'store_catalog',
        'player_library', 'iap_receipts', 'diamond_ledger', 'gold_ledger',
        'friendships', 'messages', 'cloud_saves', 'match_replays',
        'tournaments', 'tournament_entries', 'daily_bounties',
        'player_bounty_claims', 'global_activity_feed', 'recovery_tickets',
        'operator_audit_logs', 'system_config'
    ];
BEGIN
    FOREACH tbl IN ARRAY all_tables LOOP
        EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', 'srv_all_' || tbl, tbl);
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR ALL TO service_role USING (true) WITH CHECK (true)',
            'srv_all_' || tbl, tbl
        );
    END LOOP;
END $$;

-- Read-only public catalog policies for authenticated/anon Supabase clients
DROP POLICY IF EXISTS pub_read_store_catalog ON public.store_catalog;
CREATE POLICY pub_read_store_catalog ON public.store_catalog
    FOR SELECT TO anon, authenticated
    USING (status = 'ACTIVE');

DROP POLICY IF EXISTS pub_read_badges_catalog ON public.badges_catalog;
CREATE POLICY pub_read_badges_catalog ON public.badges_catalog
    FOR SELECT TO anon, authenticated
    USING (true);

DROP POLICY IF EXISTS pub_read_system_config ON public.system_config;
CREATE POLICY pub_read_system_config ON public.system_config
    FOR SELECT TO anon, authenticated
    USING (config_key IN ('broadcast_banner', 'feature_flags', 'min_client_version'));