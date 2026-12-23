"""Ring buffer of recent AI validate debates (FinRobot / TradingAgents style).

Persists bull/bear/risk notes from multi-role validate so Ideas can show a
transcript. Display only — not an entry gate. Lives under data/ (gitignored).
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALIDATE_MEMORY_FILE = "ai_validate_memory.json"
VALIDATE_MEMORY_CAP = 24
IDEAS_LIMIT = 8
# Intra-pass validates sit ~15–60s apart; the next scan is ≥15m later.
VALIDATE_PASS_GAP_SEC = 300


def _default_data_dir() -> Path:
    return Path(os.getenv("DATA_DIR", "data"))


def validate_memory_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / VALIDATE_MEMORY_FILE


def _coerce_validate_memory_cap(
    value: object, default: int = VALIDATE_MEMORY_CAP
) -> int:
    """Ring retention length, or ``default`` when bool/gap.

    FinRobot + tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1``
    / ``False→0→max(1,0)→1`` must not invent a one-row debate ring (Ops audit
    / soft-allow retention peer).
    """
    from stock_checker.entry_slots import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None:
        return int(default)
    return n


def _coerce_recent_debates_limit(
    value: object, default: int = IDEAS_LIMIT
) -> int:
    """Ideas transcript length, or ``default`` when bool/gap.

    FinRobot + tradermonty #700/#655 + xang1234/portfolio AI: ``int(True)→1``
    must not invent a one-row Ideas strip; ``False→0`` must not wipe the
    transcript.
    """
    from stock_checker.entry_slots import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None:
        return int(default)
    return n


_DEFAULT_CLIP_CHARS = 200
_DEFAULT_REASON_LINES = 8


def _coerce_clip_chars(
    value: object, default: int = _DEFAULT_CLIP_CHARS
) -> int:
    """Positive note/reason char ceiling, or ``default`` when bool/gap/≤0.

    FinRobot + tradermonty #700/#655 + xang1234/portfolio AI: ``True→1``
    must not invent a one-char Ideas note (``T…``); ``False→0`` must not
    wipe every bull/bear/risk note via ``s[: -1]``.
    """
    from stock_checker.entry_slots import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None or n <= 0:
        return int(default)
    return n


def _coerce_clip_reason_lines(
    value: object, default: int = _DEFAULT_REASON_LINES
) -> int:
    """Non-negative reason-list length, or ``default`` when bool/gap.

    FinRobot + tradermonty #700/#655 + xang1234/portfolio AI: ``True→1``
    must not invent a one-line reason strip; ``False→0`` must not wipe the
    debate reasons (Ideas limit / soft-allow strip peer — retention caps
    already refused; reason clip ceilings were still open).
    """
    from stock_checker.entry_slots import coerce_nonneg_int

    n = coerce_nonneg_int(value)
    if n is None:
        return int(default)
    return n


def _clip(text: Any, n: object = _DEFAULT_CLIP_CHARS) -> str:
    limit = _coerce_clip_chars(n)
    s = str(text or "").strip()
    if len(s) <= limit:
        return s
    return s[: limit - 1] + "…"


def _score(raw: Any) -> int | None:
    """Refuse bool/gap/NaN so Ideas cannot invent score 0 / ``True→1``.

    Missing or unreadable → ``None`` (staskh dash-for-null / portfolio AI);
    never ``float(raw or 0)`` which turned ``None``/``False`` into flat 0.
    """
    if raw is None or isinstance(raw, bool):
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    if v != v or v in (float("inf"), float("-inf")):  # NaN / inf
        return None
    return max(-100, min(100, int(v)))


def _clip_reasons(
    raw: Any,
    *,
    max_lines: object = _DEFAULT_REASON_LINES,
    line_n: object = _DEFAULT_CLIP_CHARS,
) -> list[str]:
    if not isinstance(raw, list):
        return []
    # tradermonty #700/#655 + FinRobot/xang1234: refuse bool —
    # True→1 line / True→1 char must not invent a tiny reason strip.
    lim = _coerce_clip_reason_lines(max_lines)
    out: list[str] = []
    for line in raw[:lim]:
        clipped = _clip(line, line_n)
        if clipped:
            out.append(clipped)
    return out


def load_ai_validate_memory(data_dir: Path | str) -> list[dict[str, Any]]:
    path = validate_memory_path(data_dir)
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    events = raw.get("events") if isinstance(raw, dict) else None
    if not isinstance(events, list):
        return []
    return [e for e in events if isinstance(e, dict)]


def _is_contentful_ai_validate_event(event: object) -> bool:
    """True when the row is a real debate — not a dead-LLM placeholder.

    FinRobot llm_probe + portfolio AI / xang1234 claim honesty:
    ``parse_mode=unavailable`` defaults ``action=HOLD`` and must not invent
    Book marks, debate glance counts, or a calm ``latest`` strip while Ops
    already named ``unreachable · connect``. Ideas still lists these rows
    (labeled) so friends can see the fail. Display only — not a gate.
    """
    if not isinstance(event, dict):
        return False
    mode = str(event.get("parse_mode") or "").strip().lower()
    return mode != "unavailable"


def recent_ai_debates(
    data_dir: Path | str, *, limit: int = IDEAS_LIMIT
) -> list[dict[str, Any]]:
    """Newest-first debates for Ideas (display only).

    Includes unavailable / dead-LLM rows so Ideas can label them; Book
    marks and ``summarize_ai_debates`` skip those via
    ``_is_contentful_ai_validate_event``.
    """
    lim = max(0, _coerce_recent_debates_limit(limit))
    events = load_ai_validate_memory(data_dir)
    return list(reversed(events[-lim:])) if lim else []


def latest_ai_actions(data_dir: Path | str) -> dict[str, str]:
    """Newest validate action per symbol (display only).

    Walks the ring buffer oldest→newest so the last **contentful** event
    wins. ``parse_mode=unavailable`` is skipped (dead Ollama must not invent
    HOLD marks or wipe a prior BUY). Values are BUY / HOLD / SELL. Empty
    when no memory — Book Group Matrix uses this for AI debate mark
    clusters (FinRobot / portfolio AI).
    """
    out: dict[str, str] = {}
    for e in load_ai_validate_memory(data_dir):
        if not _is_contentful_ai_validate_event(e):
            continue
        assert isinstance(e, dict)
        sym = str(e.get("symbol") or "").strip().upper()
        if not sym:
            continue
        action = str(e.get("action") or "HOLD").upper()
        if action not in {"BUY", "SELL", "HOLD"}:
            action = "HOLD"
        out[sym] = action
    return out


def latest_ai_confidences(data_dir: Path | str) -> dict[str, str]:
    """Newest validate confidence per symbol (display only).

    Walks oldest→newest so the last **contentful** event wins. Unavailable
    rows are skipped (same FinRobot refuse as ``latest_ai_actions``). Values
    are HIGH / MEDIUM / LOW. Symbols with blank/unknown confidence are
    omitted (Book treats them as none). FinRobot + portfolio AI confidence
    cluster for Group Matrix — not a research score and not a gate.
    """
    out: dict[str, str] = {}
    for e in load_ai_validate_memory(data_dir):
        if not _is_contentful_ai_validate_event(e):
            continue
        assert isinstance(e, dict)
        sym = str(e.get("symbol") or "").strip().upper()
        if not sym:
            continue
        conf = str(e.get("confidence") or "").upper()
        if conf not in {"HIGH", "MEDIUM", "LOW"}:
            out.pop(sym, None)
            continue
        out[sym] = conf
    return out


def latest_ai_gated(data_dir: Path | str) -> dict[str, bool]:
    """Newest multi-role gated flag per symbol (display only).

    Walks oldest→newest so the last **contentful** event wins. Unavailable
    rows are skipped (same FinRobot refuse as ``latest_ai_actions``). True =
    bull/bear/risk veto forced HOLD; False = debate kept without role veto.
    Symbols with no memory are omitted (Book treats them as none). FinRobot
    roles cluster for Group Matrix — not a research score and not a gate.
    """
    out: dict[str, bool] = {}
    for e in load_ai_validate_memory(data_dir):
        if not _is_contentful_ai_validate_event(e):
            continue
        assert isinstance(e, dict)
        sym = str(e.get("symbol") or "").strip().upper()
        if not sym:
            continue
        out[sym] = bool(e.get("multi_role_gated"))
    return out


def summarize_ai_debates(data_dir: Path | str) -> dict[str, Any]:
    """Compact counts from the validate ring buffer (display only).

    FinRobot-style research memory: BUY/HOLD/SELL mix + multi-role gated
    count + newest **contentful** symbol/action/confidence. Unavailable /
    dead-LLM rows are excluded from counts (they default HOLD and must not
    invent a calm debate strip). ``unavailable`` reports how many ring rows
    were skipped. Not a research score and not an entry gate.
    """
    events = load_ai_validate_memory(data_dir)
    empty: dict[str, Any] = {
        "count": 0,
        "buy": 0,
        "hold": 0,
        "sell": 0,
        "gated": 0,
        "kept": 0,
        "dropped": 0,
        "unavailable": 0,
        "latest_symbol": "",
        "latest_action": "",
        "latest_confidence": "",
        "latest_at": "",
    }
    if not events:
        return empty

    buy = hold = sell = gated = kept = dropped = unavailable = 0
    contentful: list[dict[str, Any]] = []
    for e in events:
        if not isinstance(e, dict):
            continue
        if not _is_contentful_ai_validate_event(e):
            unavailable += 1
            continue
        contentful.append(e)
        action = str(e.get("action") or "HOLD").upper()
        if action == "BUY":
            buy += 1
        elif action == "SELL":
            sell += 1
        else:
            hold += 1
        if e.get("multi_role_gated"):
            gated += 1
        if e.get("kept") is True:
            kept += 1
        elif e.get("kept") is False:
            dropped += 1

    latest = contentful[-1] if contentful else {}
    conf = str(latest.get("confidence") or "").upper()
    if conf not in {"HIGH", "MEDIUM", "LOW"}:
        conf = ""
    return {
        "count": len(contentful),
        "buy": buy,
        "hold": hold,
        "sell": sell,
        "gated": gated,
        "kept": kept,
        "dropped": dropped,
        "unavailable": unavailable,
        "latest_symbol": str(latest.get("symbol") or "").strip().upper(),
        "latest_action": str(latest.get("action") or "HOLD").upper() if contentful else "",
        "latest_confidence": conf,
        "latest_at": str(latest.get("at") or "").strip(),
    }


def _normalize_llm_unreachable_code(raw: object | None, *, blob: str = "") -> str:
    """Map a stamped field / reason blob → FinRobot probe code (not ``ok``).

    Bare codes (``connect``) and ``unreachable · connect`` bits are accepted
    without re-running free-text classify. Bool / blank / ``ok`` → ``unknown``.
    """
    from stock_checker.ollama_endpoint import (
        OLLAMA_PROBE_CODES,
        classify_ollama_error,
        coerce_ollama_unreachable_bit,
        format_ollama_unreachable_bit,
    )

    if raw is not None and not isinstance(raw, bool):
        bit = coerce_ollama_unreachable_bit(raw)
        if bit:
            # ``unreachable · connect`` → ``connect``
            code = bit.split("·", 1)[-1].strip().casefold()
            if code in OLLAMA_PROBE_CODES and code != "ok":
                return code
        low = str(raw).strip().casefold()
        if low in OLLAMA_PROBE_CODES and low != "ok":
            return low
        # Stamped ``ollama_error:timeout`` style still classifies.
        code = classify_ollama_error(raw)
        if code in OLLAMA_PROBE_CODES and code != "ok":
            return code
    if blob.strip():
        code = classify_ollama_error(blob)
        if code in OLLAMA_PROBE_CODES and code != "ok":
            return code
    # Prefer format check so unknown stays in vocabulary.
    if format_ollama_unreachable_bit("unknown"):
        return "unknown"
    return "unknown"


def _coerce_event_llm_unreachable(ai_result: dict[str, Any]) -> str:
    """FinRobot classify code for an unavailable validate row (or ``\"\"``).

    Only stamps when ``parse_mode=unavailable``. Prefers ``llm_unreachable``
    on the payload; else classifies reasons / ai_reasoning. Bool refuse →
    ``unknown``. Display/ops only — not a gate.
    """
    mode = str(ai_result.get("parse_mode") or "").strip().lower()
    if mode != "unavailable":
        return ""
    raw = ai_result.get("llm_unreachable")
    blob_parts: list[str] = []
    reasons = ai_result.get("reasons")
    if isinstance(reasons, list):
        blob_parts.extend(str(x) for x in reasons if x is not None)
    for key in ("ai_reasoning", "reasoning"):
        extra = ai_result.get(key)
        if extra is not None and not isinstance(extra, bool):
            blob_parts.append(str(extra))
    blob = " ".join(blob_parts).strip()
    if raw is None or isinstance(raw, bool):
        return _normalize_llm_unreachable_code(None, blob=blob)
    return _normalize_llm_unreachable_code(raw, blob=blob)


def _empty_llm_unreachable_detail() -> dict[str, Any]:
    return {
        "code": "",
        "at": "",
        "partial_code": "",
        "partial_at": "",
        "partial_symbol": "",
        "pass_ok": 0,
        "pass_n": 0,
    }


def _parse_validate_event_at(raw: object | None) -> datetime | None:
    """UTC stamp, or None when missing / bool / unreadable."""
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _unavailable_event_code(ev: dict[str, Any]) -> str:
    raw = ev.get("llm_unreachable")
    blob_parts: list[str] = []
    reasons = ev.get("reasons")
    if isinstance(reasons, list):
        blob_parts.extend(str(x) for x in reasons if x is not None)
    consensus = ev.get("consensus")
    if consensus is not None and not isinstance(consensus, bool):
        blob_parts.append(str(consensus))
    blob = " ".join(blob_parts).strip()
    if raw is None or isinstance(raw, bool) or not str(raw).strip():
        return _normalize_llm_unreachable_code(None, blob=blob)
    return _normalize_llm_unreachable_code(raw, blob=blob)


def _event_at_text(ev: dict[str, Any]) -> str:
    at_raw = ev.get("at")
    if at_raw is None or isinstance(at_raw, bool):
        return ""
    return str(at_raw).strip()


def _latest_validate_pass(
    events: list[dict[str, Any]], newest_idx: int
) -> list[dict[str, Any]]:
    """Events in the same scan pass as ``newest_idx`` (gap ≤ 5m)."""
    cluster = [events[newest_idx]]
    prev_at = _parse_validate_event_at(events[newest_idx].get("at"))
    for ev in reversed(events[:newest_idx]):
        at = _parse_validate_event_at(ev.get("at"))
        if prev_at is None or at is None:
            break
        gap = (prev_at - at).total_seconds()
        if gap < 0 or gap > VALIDATE_PASS_GAP_SEC:
            break
        cluster.append(ev)
        prev_at = at
    return cluster


def last_llm_unreachable_detail_from_memory(
    data_dir: Path | str,
) -> dict[str, Any]:
    """Newest unavailable → path-down or last-name timeout (FinRobot honesty).

    Same walk as ``last_llm_unreachable_from_memory``, but keeps the event
    ``at`` stamp so Ops/AI-mode glance can speak age / fresh|aging|stale
    and refuse to look like a live multi-candidate probe. A newest
    unavailable after contentful successes in the same pass is a last-name
    timeout (``partial_code``), not a dead endpoint (``code``). Empty →
    blank fields. Display/ops honesty only — not a trade gate.
    """
    events = load_ai_validate_memory(data_dir)
    newest_idx: int | None = None
    newest: dict[str, Any] | None = None
    for i in range(len(events) - 1, -1, -1):
        ev = events[i]
        mode = str(ev.get("parse_mode") or "").strip().lower()
        if mode == "unavailable":
            newest_idx = i
            newest = ev
            break
        # Newer success / contentful debate → recovered (clear stale bit).
        if mode or str(ev.get("action") or "").strip():
            return _empty_llm_unreachable_detail()
    if newest_idx is None or newest is None:
        return _empty_llm_unreachable_detail()

    code = _unavailable_event_code(newest)
    at = _event_at_text(newest)
    cluster = _latest_validate_pass(events, newest_idx)
    pass_n = len(cluster)
    pass_ok = sum(1 for ev in cluster if _is_contentful_ai_validate_event(ev))
    if pass_ok > 0:
        sym_raw = newest.get("symbol")
        symbol = (
            ""
            if sym_raw is None or isinstance(sym_raw, bool)
            else str(sym_raw).strip().upper()
        )
        return {
            "code": "",
            "at": "",
            "partial_code": code,
            "partial_at": at,
            "partial_symbol": symbol,
            "pass_ok": pass_ok,
            "pass_n": pass_n,
        }
    return {
        "code": code,
        "at": at,
        "partial_code": "",
        "partial_at": "",
        "partial_symbol": "",
        "pass_ok": 0,
        "pass_n": pass_n,
    }


def ai_mode_llm_runtime_fields(
    detail: dict[str, Any] | None,
) -> dict[str, Any]:
    """Map last-known detail onto AI-mode glance runtime keys."""
    d = detail if isinstance(detail, dict) else {}

    def _text(key: str) -> str:
        raw = d.get(key)
        if raw is None or isinstance(raw, bool):
            return ""
        return str(raw).strip()

    def _count(key: str) -> int:
        raw = d.get(key)
        if raw is None or isinstance(raw, bool):
            return 0
        try:
            n = int(raw)
        except (TypeError, ValueError):
            return 0
        return n if n > 0 else 0

    return {
        "llm_unreachable": _text("code"),
        "llm_unreachable_at": _text("at"),
        "llm_last_timeout": _text("partial_code"),
        "llm_last_timeout_at": _text("partial_at"),
        "llm_last_timeout_symbol": _text("partial_symbol"),
        "llm_pass_ok": _count("pass_ok"),
        "llm_pass_n": _count("pass_n"),
    }


def last_llm_unreachable_from_memory(data_dir: Path | str) -> str:
    """Newest AI-validate ring → FinRobot classify when the path is down.

    Walks newest→oldest. First ``parse_mode=unavailable`` speaks its
    ``llm_unreachable`` (or re-classifies reasons/consensus) only when that
    pass has no contentful success. A last-name timeout after successes
    stays off this bit. A newer contentful debate clears the bit so Ops
    cannot keep a stale ``unreachable · connect`` after recovery. Empty
    memory → ``\"\"``. Zero-latency Ops stamp — **not** a live
    multi-candidate probe. Prefer ``last_llm_unreachable_detail_from_memory``
    when age/at/partial matter. Display/ops honesty only — not a trade gate.
    """
    return str(last_llm_unreachable_detail_from_memory(data_dir).get("code") or "")


def record_ai_validate(
    data_dir: Path | str,
    ai_result: dict[str, Any] | None,
    *,
    symbol: str | None = None,
    kept: bool | None = None,
    cap: int = VALIDATE_MEMORY_CAP,
) -> None:
    """Append one validate debate; keep the newest ``cap`` rows."""
    if not isinstance(ai_result, dict) or not ai_result:
        return
    sym = str(symbol or ai_result.get("symbol") or "").strip().upper()
    if not sym:
        return
    action = str(ai_result.get("action") or "HOLD").upper()
    if action not in {"BUY", "SELL", "HOLD"}:
        action = "HOLD"
    confidence = str(ai_result.get("confidence") or "").upper()
    if confidence not in {"HIGH", "MEDIUM", "LOW"}:
        confidence = ""
    reasons = ai_result.get("reasons") if isinstance(ai_result.get("reasons"), list) else []
    consensus = _clip(ai_result.get("reasoning") or "")
    if not consensus and reasons:
        # Multi-role packs consensus last; single-role uses first reason.
        consensus = _clip(reasons[-1] if len(reasons) > 1 else reasons[0])
    event = {
        "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "symbol": sym,
        "action": action,
        "confidence": confidence,
        "score": _score(ai_result.get("score")),
        "parse_mode": str(ai_result.get("parse_mode") or ""),
        "llm_unreachable": _coerce_event_llm_unreachable(ai_result),
        "multi_role_gated": bool(ai_result.get("multi_role_gated")),
        "bull_bias": str(ai_result.get("bull_bias") or "").upper(),
        "bear_bias": str(ai_result.get("bear_bias") or "").upper(),
        "risk_ok": ai_result.get("risk_ok"),
        "bull_note": _clip(ai_result.get("bull_note") or ""),
        "bear_note": _clip(ai_result.get("bear_note") or ""),
        "risk_note": _clip(ai_result.get("risk_note") or ""),
        "consensus": consensus,
        "reasons": _clip_reasons(reasons),
        "kept": None if kept is None else bool(kept),
    }
    # Recover notes from reasons when multi-role fields missing (older payloads).
    if not event["bull_note"] and reasons:
        for line in reasons:
            s = str(line or "")
            if s.lower().startswith("bull:"):
                event["bull_note"] = _clip(s.split(":", 1)[-1])
            elif s.lower().startswith("bear:"):
                event["bear_note"] = _clip(s.split(":", 1)[-1])
            elif s.lower().startswith("risk:"):
                event["risk_note"] = _clip(s.split(":", 1)[-1])
    path = validate_memory_path(data_dir)
    events = load_ai_validate_memory(data_dir)
    events.append(event)
    # Ops audit / soft-allow retention already refused bool; AI debate ring
    # was still open to int(True)→1 / False→0→max(1,0)→1.
    keep = max(1, _coerce_validate_memory_cap(cap))
    events = events[-keep:]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"updated_at": events[-1]["at"], "events": events}, indent=2)
            + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass
