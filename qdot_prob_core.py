"""
QDot Launcher OS — Universal Probability & Human-Mistake Intelligence Engine
© 2026 QDot Games. All Rights Reserved.
Zero-external-dependency mathematical core for any future OTA game.
"""

import hashlib
import json
import math
import random
import statistics


class PositionEvaluator:
    """
    Evaluates abstract state-action candidate scores, risk-reward matrices,
    and normalized win probabilities (0.0 to 1.0).
    """

    def __init__(self, risk_aversion: float = 0.35) -> None:
        self.risk_aversion = max(0.0, min(1.0, float(risk_aversion)))

    @staticmethod
    def sigmoid(x: float) -> float:
        clamped = max(-30.0, min(30.0, float(x)))
        return 1.0 / (1.0 + math.exp(-clamped))

    def score_candidates(
        self,
        candidates: list[dict],
        state_advantage: float = 0.0,
    ) -> list[dict]:
        """
        Each candidate dict may contain:
          - action_id: str | int
          - base_value: float (expected tactical/positional gain)
          - risk: float (0.0..1.0 downside exposure)
          - reward_upside: float (0.0..1.0 upside potential)
          - threat_coverage: float (0.0..1.0 defensive value)
        Returns candidates sorted descending by composite_score with win_prob.
        """
        if not candidates:
            return []

        scored: list[dict] = []
        for idx, item in enumerate(candidates):
            action_id = item.get("action_id", f"act_{idx}")
            base_val = float(item.get("base_value", 0.0))
            risk = max(0.0, min(1.0, float(item.get("risk", 0.2))))
            upside = max(0.0, min(1.0, float(item.get("reward_upside", 0.5))))
            defense = max(0.0, min(1.0, float(item.get("threat_coverage", 0.5))))

            # Risk-reward utility adjusted by current state advantage
            risk_penalty = risk * (1.0 + self.risk_aversion) * (1.15 if state_advantage > 0.25 else 0.85)
            upside_bonus = upside * (1.20 if state_advantage < -0.25 else 0.90)
            composite = base_val + (upside_bonus * 2.5) + (defense * 1.8) - (risk_penalty * 2.2)

            win_prob = self.sigmoid((composite + state_advantage * 1.5) * 0.45)
            scored.append(
                {
                    "action_id": action_id,
                    "composite_score": round(composite, 6),
                    "win_probability": round(max(0.0, min(1.0, win_prob)), 6),
                    "risk": round(risk, 4),
                    "reward_upside": round(upside, 4),
                    "threat_coverage": round(defense, 4),
                    "meta": item.get("meta", {}),
                }
            )

        scored.sort(key=lambda c: c["composite_score"], reverse=True)
        return scored

    def evaluate_risk_reward_matrix(
        self,
        outcomes: list[tuple[float, float]],
    ) -> dict:
        """
        Evaluates a list of (probability, payoff) tuples for an abstract action.
        Returns expected_value, variance, sharpe_like_ratio, and win_probability.
        """
        if not outcomes:
            return {
                "expected_value": 0.0,
                "std_dev": 0.0,
                "risk_adjusted_score": 0.0,
                "win_probability": 0.5,
            }

        total_prob = sum(max(0.0, float(p)) for p, _ in outcomes)
        if total_prob <= 0.0:
            total_prob = 1.0

        norm_outcomes = [(max(0.0, float(p)) / total_prob, float(v)) for p, v in outcomes]
        ev = sum(p * v for p, v in norm_outcomes)
        variance = sum(p * ((v - ev) ** 2) for p, v in norm_outcomes)
        std_dev = math.sqrt(max(0.0, variance))
        risk_adj = ev - (self.risk_aversion * std_dev)
        win_prob = self.sigmoid(risk_adj * 0.5)

        return {
            "expected_value": round(ev, 6),
            "std_dev": round(std_dev, 6),
            "risk_adjusted_score": round(risk_adj, 6),
            "win_probability": round(win_prob, 6),
        }


class PatternMemoryTracker:
    """
    Analyzes player move histories (corner/center bias, aggression index,
    bluff frequency, risk tolerance) to update their ai_ghost_profile JSON.
    """

    DEFAULT_PROFILE = {
        "samples_analyzed": 0,
        "corner_bias": 0.25,
        "center_bias": 0.50,
        "aggression_index": 0.50,
        "bluff_frequency": 0.15,
        "risk_tolerance": 0.50,
        "personality_archetype": "Tactician",
        "pattern_entropy": 0.50,
        "signature_hash": "",
    }

    def update_ghost_profile(
        self,
        existing_profile: dict | None,
        move_history: list[dict],
    ) -> dict:
        """
        Move history entries may include:
          - zone: 'corner' | 'edge' | 'center' | str
          - is_aggressive: bool
          - is_bluff: bool
          - risk_taken: float (0.0..1.0)
        Uses exponential moving average to blend new telemetry into ai_ghost_profile.
        """
        profile = dict(self.DEFAULT_PROFILE)
        if isinstance(existing_profile, dict):
            for k, v in existing_profile.items():
                if k in profile:
                    profile[k] = v

        if not move_history:
            profile["signature_hash"] = self._compute_signature(profile)
            return profile

        n = len(move_history)
        corner_hits = sum(1 for m in move_history if str(m.get("zone", "")).lower() == "corner")
        center_hits = sum(1 for m in move_history if str(m.get("zone", "")).lower() == "center")
        aggr_hits = sum(1 for m in move_history if bool(m.get("is_aggressive", False)))
        bluff_hits = sum(1 for m in move_history if bool(m.get("is_bluff", False)))
        risks = [max(0.0, min(1.0, float(m.get("risk_taken", 0.5)))) for m in move_history]

        batch_corner = corner_hits / n
        batch_center = center_hits / n
        batch_aggr = aggr_hits / n
        batch_bluff = bluff_hits / n
        batch_risk = statistics.fmean(risks) if risks else 0.5

        prev_n = int(profile.get("samples_analyzed", 0))
        alpha = 0.35 if prev_n > 0 else 1.0

        profile["corner_bias"] = round((1.0 - alpha) * float(profile["corner_bias"]) + alpha * batch_corner, 4)
        profile["center_bias"] = round((1.0 - alpha) * float(profile["center_bias"]) + alpha * batch_center, 4)
        profile["aggression_index"] = round((1.0 - alpha) * float(profile["aggression_index"]) + alpha * batch_aggr, 4)
        profile["bluff_frequency"] = round((1.0 - alpha) * float(profile["bluff_frequency"]) + alpha * batch_bluff, 4)
        profile["risk_tolerance"] = round((1.0 - alpha) * float(profile["risk_tolerance"]) + alpha * batch_risk, 4)
        profile["samples_analyzed"] = prev_n + n

        # Shannon-style zone entropy for predictability metric
        edge_hits = max(0, n - corner_hits - center_hits)
        counts = [corner_hits, center_hits, edge_hits]
        entropy = 0.0
        for c in counts:
            if c > 0:
                p = c / n
                entropy -= p * math.log(p, 3)
        profile["pattern_entropy"] = round(max(0.0, min(1.0, entropy)), 4)

        # Classify emergent personality archetype
        aggr = float(profile["aggression_index"])
        risk_t = float(profile["risk_tolerance"])
        ent = float(profile["pattern_entropy"])
        if aggr >= 0.62 and risk_t >= 0.55:
            profile["personality_archetype"] = "Aggressor"
        elif ent >= 0.68 or float(profile["bluff_frequency"]) >= 0.30:
            profile["personality_archetype"] = "Improviser"
        else:
            profile["personality_archetype"] = "Tactician"

        profile["signature_hash"] = self._compute_signature(profile)
        return profile

    @staticmethod
    def _compute_signature(profile: dict) -> str:
        payload = json.dumps(
            {
                "c": profile.get("corner_bias"),
                "m": profile.get("center_bias"),
                "a": profile.get("aggression_index"),
                "b": profile.get("bluff_frequency"),
                "r": profile.get("risk_tolerance"),
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class CognitivePressureEngine:
    """
    Computes real-time bot cognitive load (0.0 to 1.0) based on branching
    complexity, score deficit, remaining turns, and sudden opponent pattern shifts.
    """

    def compute_pressure(
        self,
        branching_factor: int = 8,
        score_deficit: float = 0.0,
        remaining_turns: int = 10,
        opponent_pattern_shift: float = 0.0,
    ) -> float:
        """
        - branching_factor: number of legal/plausible actions (>= 1)
        - score_deficit: positive when bot is behind (e.g., opponent_score - bot_score)
        - remaining_turns: turns left in match/round (>= 1)
        - opponent_pattern_shift: 0.0..1.0 sudden deviation from tracked ghost profile
        """
        bf = max(1, int(branching_factor))
        branch_load = min(1.0, math.log(bf + 1.0, 2.0) / 5.5)

        # Deficit pressure increases non-linearly when trailing
        deficit_norm = max(0.0, min(1.0, math.tanh(max(0.0, float(score_deficit)) / 25.0)))

        # Time/turn scarcity pressure
        turns = max(1, int(remaining_turns))
        urgency = min(1.0, 1.0 / math.sqrt(turns))

        shift_load = max(0.0, min(1.0, float(opponent_pattern_shift)))

        pressure = (
            0.30 * branch_load
            + 0.30 * deficit_norm
            + 0.22 * urgency
            + 0.18 * shift_load
        )
        return round(max(0.0, min(1.0, pressure)), 4)


class HumanImperfectionFilter:
    """
    Softmax Temperature Sampling engine.
    Converts candidate move scores into a temperature-scaled probability distribution:
        P_i = exp(score_i / T) / sum(exp(score_j / T))
    Temperature T scales dynamically with Cognitive Pressure and Personality Profile
    (Tactician, Aggressor, Improviser). No hardcoded turn-modulo mistake rules.
    """

    PERSONALITY_TEMP_MULTIPLIER = {
        "Tactician": 0.80,
        "Aggressor": 1.15,
        "Improviser": 1.35,
    }

    def compute_temperature(
        self,
        cognitive_pressure: float,
        personality: str = "Tactician",
        skill_rating: int = 1000,
    ) -> float:
        pressure = max(0.0, min(1.0, float(cognitive_pressure)))
        mult = self.PERSONALITY_TEMP_MULTIPLIER.get(personality, 1.0)
        # Higher skill dampens baseline temperature; pressure raises it naturally
        skill_factor = max(0.45, min(1.60, 1200.0 / max(400.0, float(skill_rating))))
        base_temp = 0.22 + (1.65 * (pressure ** 1.35))
        temperature = max(0.08, min(4.50, base_temp * mult * skill_factor))
        return round(temperature, 6)

    def sample_action(
        self,
        scored_candidates: list[dict],
        cognitive_pressure: float,
        personality: str = "Tactician",
        skill_rating: int = 1000,
        seed: int | None = None,
    ) -> dict:
        if not scored_candidates:
            return {"selected": None, "temperature": 0.0, "probabilities": []}

        temperature = self.compute_temperature(cognitive_pressure, personality, skill_rating)
        scores = [float(c["composite_score"]) for c in scored_candidates]
        max_score = max(scores)

        # Numerically stable softmax
        exps = [math.exp((s - max_score) / temperature) for s in scores]
        total_exp = sum(exps) or 1.0
        probs = [e / total_exp for e in exps]

        rng = random.Random(seed) if seed is not None else random.Random()
        r = rng.random()
        cumulative = 0.0
        chosen_idx = len(scored_candidates) - 1
        for i, p in enumerate(probs):
            cumulative += p
            if r <= cumulative:
                chosen_idx = i
                break

        distribution = [
            {
                "action_id": scored_candidates[i]["action_id"],
                "composite_score": scored_candidates[i]["composite_score"],
                "probability": round(probs[i], 6),
            }
            for i in range(len(scored_candidates))
        ]

        return {
            "selected": scored_candidates[chosen_idx],
            "selected_rank": chosen_idx + 1,
            "temperature": temperature,
            "cognitive_pressure": cognitive_pressure,
            "personality": personality,
            "probabilities": distribution,
        }


class DynamicWorldDirector:
    """
    Generates non-scripted probabilistic world events (weather hazards, cargo risk
    multipliers, traffic spikes, economic shocks) for simulation games scaled
    dynamically to player skill.
    """

    EVENT_DOMAINS = (
        ("WEATHER_HAZARD", "Ion Storm Front", 1.15, 1.85),
        ("CARGO_RISK", "Orbital Customs Inspection", 1.10, 1.75),
        ("TRAFFIC_SPIKE", "Hyper-Lane Congestion", 1.05, 1.60),
        ("ECONOMIC_SHOCK", "Liquidity Crunch", 1.20, 2.10),
        ("TAILWIND_SURGE", "Solar Slipstream Window", 0.85, 1.35),
    )

    def generate_world_event(
        self,
        player_elo: int = 1000,
        volatility_seed: str | None = None,
    ) -> dict:
        skill_norm = max(0.0, min(1.0, (float(player_elo) - 800.0) / 1400.0))
        if volatility_seed is not None:
            digest = hashlib.sha256(volatility_seed.encode("utf-8")).hexdigest()
            rng = random.Random(int(digest[:12], 16))
        else:
            rng = random.Random()

        # Higher skill slightly increases hazard probability and variance
        hazard_trigger_prob = 0.25 + (0.45 * skill_norm)
        triggered = rng.random() < hazard_trigger_prob

        if not triggered:
            return {
                "event_triggered": False,
                "event_type": "CLEAR_CONDITIONS",
                "title": "Nominal Sector Conditions",
                "risk_multiplier": 1.0,
                "reward_multiplier": 1.0,
                "severity": 0.0,
            }

        domain, title, min_mult, max_mult = rng.choice(self.EVENT_DOMAINS)
        severity = round(min(1.0, max(0.1, rng.betavariate(1.5 + skill_norm, 2.2))), 4)
        risk_mult = round(min_mult + (max_mult - min_mult) * severity, 3)
        reward_mult = round(1.0 + (risk_mult - 1.0) * 0.85, 3)

        return {
            "event_triggered": True,
            "event_type": domain,
            "title": title,
            "severity": severity,
            "risk_multiplier": risk_mult,
            "reward_multiplier": reward_mult,
        }


class QDotBrainOrchestrator:
    """Convenience facade uniting all 5 mathematical engines for API & local SDK calls."""

    def __init__(self) -> None:
        self.evaluator = PositionEvaluator()
        self.tracker = PatternMemoryTracker()
        self.pressure_engine = CognitivePressureEngine()
        self.imperfection_filter = HumanImperfectionFilter()
        self.world_director = DynamicWorldDirector()

    def decide(
        self,
        candidates: list[dict],
        state_advantage: float = 0.0,
        branching_factor: int = 8,
        score_deficit: float = 0.0,
        remaining_turns: int = 10,
        opponent_pattern_shift: float = 0.0,
        personality: str = "Tactician",
        skill_rating: int = 1000,
        seed: int | None = None,
    ) -> dict:
        scored = self.evaluator.score_candidates(candidates, state_advantage=state_advantage)
        pressure = self.pressure_engine.compute_pressure(
            branching_factor=branching_factor or max(1, len(candidates)),
            score_deficit=score_deficit,
            remaining_turns=remaining_turns,
            opponent_pattern_shift=opponent_pattern_shift,
        )
        decision = self.imperfection_filter.sample_action(
            scored_candidates=scored,
            cognitive_pressure=pressure,
            personality=personality,
            skill_rating=skill_rating,
            seed=seed,
        )
        return decision