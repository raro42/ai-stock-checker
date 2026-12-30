"""Speak OpenBB ``/health`` warn fields for host healthcheck + watchdog.

HTTP 200 + ``ok: true`` must not hide ledger damage, thin trades/holdings
(+ skipped vs usable remainder + severity lean + share Δ / lean vs Δ /
Δ lead ownership + Δ lead size), thin-shards mood (+ lean / share Δ /
lean vs Δ / Δ lead when a short mood bit hid them), last-known LLM
death, Debate unavailable ownership (+ lean / share Δ / lean vs Δ /
Δ lead / Δ lead size when the clipped glance line hid them — shared
``debate_honesty_cascade_parts`` / ``append_debate_honesty_cascade`` also
feed the desk Debate fold and OpenBB ``Debate:`` widgets),
thin realized closes (+ lean / share Δ / lean vs Δ / Δ lead / Δ lead
size when the glance line hid them — shared
``append_realized_honesty_cascade`` also feeds OpenBB realized table
sentinels), or Book ``live RR thin`` that ``/health`` already names
(FinRobot / portfolio AI / xang1234 claim honesty). All-ok / hit /
unmarked / cost-only books stay quiet.

Used by ``scripts/healthcheck.sh``, ``scripts/watchdog.sh``,
``scripts/openbb_connection_check.sh``, ``scripts/smoke_desk_http.sh``,
``scripts/morning_briefing.sh``, and ``scripts/ensure_overnight_loops.sh``.
Stdlib only — host scripts must not import numpy/desk. Display/ops only;
not an entry gate.
"""

from __future__ import annotations

import json
import sys
from typing import Any


def _clip(bit: str, n: int = 120) -> str:
    s = str(bit or "").strip()
    if len(s) <= n:
        return s
    return s[: max(0, n - 1)] + "…"


def _nonneg_int(raw: Any) -> int:
    if isinstance(raw, bool) or raw is None:
        return 0
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return 0
    return n if n > 0 else 0


def _finite_pct(raw: Any) -> float | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    return v


def _share_pct_print(pct: float) -> str:
    """Share print — tenths so ``2/3`` cannot print whole ``67%``."""
    from stock_checker.risk_halts import format_pp

    return f"{format_pp(float(pct))}%"


def _holdings_skipped_sides(h: dict[str, Any]) -> str:
    """Named skipped|usable sides from /health louder/quieter pcts."""
    lead = str(h.get("holdings_skipped_vs_usable_delta_lead") or "").strip().casefold()
    louder = _finite_pct(
        h.get("holdings_skipped_vs_usable_delta_lead_size_louder_pct")
    )
    quieter = _finite_pct(
        h.get("holdings_skipped_vs_usable_delta_lead_size_quieter_pct")
    )
    if lead not in {"skipped", "usable"} or louder is None or quieter is None:
        return ""
    if quieter <= 0:
        return ""
    if lead == "skipped":
        return (
            f"skipped {_share_pct_print(louder)} · "
            f"usable {_share_pct_print(quieter)}"
        )
    return (
        f"usable {_share_pct_print(louder)} · "
        f"skipped {_share_pct_print(quieter)}"
    )


def _holdings_vs_usable(h: dict[str, Any], *, skipped: int) -> str:
    """Usable remainder when skipped share already spoke (Mode A vs-ready peer).

    Absolute ``K skipped · hot · P%`` alone hid whether open-lot claims still
    have usable peers — ``/health`` already stamps ``holdings_usable`` /
    ``holdings_usable_share_*``. Bool invent refuse on usable count.
    """
    if skipped <= 0:
        return ""
    usable = _nonneg_int(h.get("holdings_usable"))
    # All-skipped still speaks vs 0 when share meta is present (desk peer).
    # Missing usable field + no severity/pct → stay quiet (legacy bodies).
    sev = str(h.get("holdings_usable_share_severity") or "").strip()
    pct = _finite_pct(h.get("holdings_usable_share_pct"))
    if (
        usable == 0
        and "holdings_usable" not in h
        and not sev
        and pct is None
    ):
        return ""
    if sev and pct is not None:
        return f"vs {usable} usable · {sev} · {_share_pct_print(pct)}"
    if pct is not None:
        return f"vs {usable} usable · {_share_pct_print(pct)}"
    if sev:
        return f"vs {usable} usable · {sev}"
    # Count alone when share meta absent but usable field was stamped.
    if "holdings_usable" in h:
        return f"vs {usable} usable"
    return ""


def _holdings_skipped_vs_usable_lean(h: dict[str, Any]) -> str:
    """Severity lean when vs usable already spoke (Mode A missing-vs-ready peer).

    Share labels alone hid whether skipped/usable bands agree — ``/health``
    already stamps ``holdings_skipped_vs_usable_lean``. Empty/non-str quiet;
    refuse bool invent (truthy lean_warn alone does not speak).
    """
    lean = h.get("holdings_skipped_vs_usable_lean")
    if not isinstance(lean, str):
        return ""
    return lean.strip()


def _signed_pp(raw: Any) -> str:
    """Format ±Npp from /health delta_pp; refuse bool invent.

    One decimal so Debate ``8.3 − 91.7`` cannot print whole ``-84pp``.
    Exact whole gaps stay compact (``+50pp``).
    """
    if isinstance(raw, bool) or raw is None:
        return ""
    try:
        pp = float(raw)
    except (TypeError, ValueError):
        return ""
    if pp != pp:  # NaN
        return ""
    from stock_checker.risk_halts import format_pp

    shown = format_pp(pp)
    return f"+{shown}pp" if pp > 0 else f"{shown}pp"


def _holdings_skipped_vs_usable_delta(h: dict[str, Any], *, lean: str) -> str:
    """Share Δ + lean vs Δ when lean already spoke (Mode A share-Δ peer).

    Lean alone hid skipped%−usable% spread — ``/health`` already stamps
    ``holdings_skipped_vs_usable_delta_*`` / ``lean_vs_delta``. Wide|thin
    speaks ``Δ sev · ±Npp``; mid clash speaks lean-vs-Δ only. Refuse bool
    invent on pp / lean_vs_delta / severity.
    """
    if not lean:
        return ""
    parts: list[str] = []
    sev = h.get("holdings_skipped_vs_usable_delta_severity")
    if isinstance(sev, str):
        sev_s = sev.strip().casefold()
    else:
        sev_s = ""
    pp_bit = _signed_pp(h.get("holdings_skipped_vs_usable_delta_pp"))
    if sev_s in {"wide", "thin"} and pp_bit:
        parts.append(f"Δ {sev_s} · {pp_bit}")
    lvd = h.get("holdings_skipped_vs_usable_lean_vs_delta")
    if isinstance(lvd, str):
        lvd_s = lvd.strip()
        if lvd_s:
            parts.append(f"lean vs Δ {lvd_s}")
    return " · ".join(parts)


def _holdings_skipped_vs_usable_delta_lead(
    h: dict[str, Any], *, lean: str, delta: str
) -> str:
    """Δ lead ownership when lean vs Δ already spoke (Mode A Δ-lead peer).

    Signed ±pp / named sides alone hid which open-lot sleeve owns the
    spread — ``/health`` already stamps
    ``holdings_skipped_vs_usable_delta_lead``. Speak only after lean + a
    spoken lean-vs-Δ ``align ·`` bit (mid clash / missing Δ stay silent).
    Refuse bool invent on lead. xang1234 theme_market_summary runtime-init
    adapted: do not print a calm ownership summary without the stamped
    lead field wired.
    """
    if not lean or not delta:
        return ""
    if "lean vs Δ align ·" not in delta:
        return ""
    lead = h.get("holdings_skipped_vs_usable_delta_lead")
    if isinstance(lead, bool) or not isinstance(lead, str):
        return ""
    lead_s = lead.strip().casefold()
    if lead_s not in {"skipped", "usable"}:
        return ""
    return f"Δ lead · {lead_s}"


def _holdings_skipped_vs_usable_delta_lead_size(
    h: dict[str, Any], *, lead: str
) -> str:
    """Δ lead size · N× when ownership lead already spoke (Mode A peer).

    Lead name / named sides alone hid how many times louder owns quieter
    — ``/health`` already stamps
    ``holdings_skipped_vs_usable_delta_lead_size``. Speak only after a
    spoken ``Δ lead ·`` bit; quieter 0% / missing size stay silent.
    Refuse bool invent on size. portfolio AI count≠share + xang1234
    after Δ lead left magnitude unlabeled.
    """
    if not lead or "Δ lead ·" not in lead:
        return ""
    raw = h.get("holdings_skipped_vs_usable_delta_lead_size")
    if isinstance(raw, bool) or raw is None:
        return ""
    try:
        size = float(raw)
    except (TypeError, ValueError):
        return ""
    if size != size or size <= 0:  # NaN / non-positive
        return ""
    quieter = _finite_pct(
        h.get("holdings_skipped_vs_usable_delta_lead_size_quieter_pct")
    )
    if quieter is not None and quieter <= 0:
        return ""
    return f"Δ lead size · {size:g}×"


def _thin_shards_vs_ok_lean(h: dict[str, Any]) -> str:
    """Severity lean when thin-shards mood already spoke (holdings peer).

    Mood/share labels alone hid whether thin/ok bands agree — ``/health``
    already stamps ``thin_shards_vs_ok_lean``. Empty/non-str quiet; refuse
    bool invent.
    """
    lean = h.get("thin_shards_vs_ok_lean")
    if not isinstance(lean, str):
        return ""
    return lean.strip()


def _thin_shards_vs_ok_delta(h: dict[str, Any], *, lean: str) -> str:
    """Share Δ + lean vs Δ when lean already spoke (holdings peer).

    Lean alone hid thin%−ok% spread — ``/health`` already stamps
    ``thin_shards_vs_ok_delta_*`` / ``lean_vs_delta``. Wide|thin speaks
    ``Δ sev · ±Npp``; mid clash speaks lean-vs-Δ only. Refuse bool invent.
    """
    if not lean:
        return ""
    parts: list[str] = []
    sev = h.get("thin_shards_vs_ok_delta_severity")
    if isinstance(sev, str):
        sev_s = sev.strip().casefold()
    else:
        sev_s = ""
    pp_bit = _signed_pp(h.get("thin_shards_vs_ok_delta_pp"))
    if sev_s in {"wide", "thin"} and pp_bit:
        parts.append(f"Δ {sev_s} · {pp_bit}")
    lvd = h.get("thin_shards_vs_ok_lean_vs_delta")
    if isinstance(lvd, str):
        lvd_s = lvd.strip()
        if lvd_s:
            parts.append(f"lean vs Δ {lvd_s}")
    return " · ".join(parts)


def _thin_shards_vs_ok_delta_lead(
    h: dict[str, Any], *, lean: str, delta: str
) -> str:
    """Δ lead ownership when lean vs Δ already spoke (holdings peer).

    Signed ±pp / short mood alone hid which shard sleeve owns the spread
    — ``/health`` already stamps ``thin_shards_vs_ok_delta_lead``. Speak
    only after lean + a spoken lean-vs-Δ ``align ·`` bit. Refuse bool
    invent. xang1234 theme_market_summary runtime-init adapted: do not
    print calm ownership without the stamped lead field wired.
    """
    if not lean or not delta:
        return ""
    if "lean vs Δ align ·" not in delta:
        return ""
    lead = h.get("thin_shards_vs_ok_delta_lead")
    if isinstance(lead, bool) or not isinstance(lead, str):
        return ""
    lead_s = lead.strip().casefold()
    if lead_s not in {"thin", "ok"}:
        return ""
    return f"Δ lead · {lead_s}"


def _debate_unavailable_vs_contentful_lean(h: dict[str, Any]) -> str:
    """Severity lean when Debate unavailable share already spoke.

    Clipped 96-char ``debate`` glance alone hid whether unavailable /
    contentful bands agree — ``/health`` already stamps
    ``debate_unavailable_vs_contentful_lean``. Empty/non-str quiet; refuse
    bool invent. Thin-shards / holdings skipped-vs-usable lean peer.
    """
    lean = h.get("debate_unavailable_vs_contentful_lean")
    if not isinstance(lean, str):
        return ""
    return lean.strip()


def _debate_unavailable_vs_contentful_delta(
    h: dict[str, Any], *, lean: str
) -> str:
    """Share Δ + lean vs Δ when Debate lean already spoke.

    Lean alone hid unavailable%−contentful% spread — ``/health`` already
    stamps ``debate_unavailable_vs_contentful_delta_*`` / ``lean_vs_delta``.
    Wide|thin speaks ``Δ sev · ±Npp``; mid clash speaks lean-vs-Δ only.
    Refuse bool invent. Thin-shards / holdings share-Δ peer.
    """
    if not lean:
        return ""
    parts: list[str] = []
    sev = h.get("debate_unavailable_vs_contentful_delta_severity")
    if isinstance(sev, str):
        sev_s = sev.strip().casefold()
    else:
        sev_s = ""
    pp_bit = _signed_pp(h.get("debate_unavailable_vs_contentful_delta_pp"))
    if sev_s in {"wide", "thin"} and pp_bit:
        parts.append(f"Δ {sev_s} · {pp_bit}")
    lvd = h.get("debate_unavailable_vs_contentful_lean_vs_delta")
    if isinstance(lvd, str):
        lvd_s = lvd.strip()
        if lvd_s:
            parts.append(f"lean vs Δ {lvd_s}")
    return " · ".join(parts)


def _debate_unavailable_delta_lead(
    h: dict[str, Any], *, lean: str = "", delta: str = ""
) -> str:
    """Δ lead ownership when lean vs Δ already spoke (holdings peer).

    Clipped 96-char ``debate`` glance + named sides alone hid which Ideas
    ring sleeve owns the spread — ``/health`` already stamps
    ``debate_unavailable_vs_contentful_delta_lead``. Speak only after a
    spoken lean-vs-Δ ``align ·`` bit (structured Δ cascade preferred;
    fall back to raw ``lean_vs_delta`` when lean meta was quiet). Refuse
    bool invent on lead. FinRobot / portfolio AI / xang1234 after
    sides-only left ownership unlabeled on host honesty.
    """
    _ = lean  # cascade peer; Δ string already gates align
    if delta:
        if "lean vs Δ align ·" not in delta:
            return ""
    else:
        lvd = h.get("debate_unavailable_vs_contentful_lean_vs_delta")
        if not isinstance(lvd, str) or "align ·" not in lvd:
            return ""
    lead = h.get("debate_unavailable_vs_contentful_delta_lead")
    if isinstance(lead, bool) or not isinstance(lead, str):
        return ""
    lead_s = lead.strip().casefold()
    if lead_s not in {"unavailable", "contentful"}:
        return ""
    return f"Δ lead · {lead_s}"


def _debate_unavailable_delta_lead_size(
    h: dict[str, Any], *, lead: str
) -> str:
    """Δ lead size · N× when Debate ownership lead already spoke.

    Lead name / named sides alone hid louder÷quieter magnitude —
    ``/health`` already stamps
    ``debate_unavailable_vs_contentful_delta_lead_size``. Quieter 0% /
    missing size stay silent. Refuse bool invent on size. portfolio AI
    count≠share + FinRobot / xang1234 after Δ lead left magnitude
    unlabeled on host honesty.
    """
    if not lead or "Δ lead ·" not in lead:
        return ""
    raw = h.get("debate_unavailable_vs_contentful_delta_lead_size")
    if isinstance(raw, bool) or raw is None:
        return ""
    try:
        size = float(raw)
    except (TypeError, ValueError):
        return ""
    if size != size or size <= 0:  # NaN / non-positive
        return ""
    quieter = _finite_pct(
        h.get("debate_unavailable_vs_contentful_delta_lead_quieter_pct")
    )
    if quieter is not None and quieter <= 0:
        return ""
    return f"Δ lead size · {size:g}×"


def debate_honesty_cascade_parts(h: dict[str, Any]) -> list[str]:
    """Lean · Δ · lead · size · named sides chunks for a clipped Debate glance.

    Same phrases as ``append_debate_honesty_cascade`` (``sides`` prefix) so
    the desk fold shows only chunks the 96-char line dropped, and OpenBB
    ``Debate:`` widgets do not double-speak. Empty/non-dict → ``[]``. Bool
    invent stays inside the piece helpers (bool sides stay silent).
    Display only.
    """
    if not isinstance(h, dict):
        return []
    parts: list[str] = []
    lean = _debate_unavailable_vs_contentful_lean(h)
    if lean:
        parts.append(lean)
    delta = _debate_unavailable_vs_contentful_delta(h, lean=lean)
    if delta:
        # Split on the lean-vs-Δ join so a clip that kept ``Δ wide · +Npp``
        # does not force that prefix into the fold again.
        marker = " · lean vs Δ "
        if marker in delta:
            head, tail = delta.split(marker, 1)
            if head:
                parts.append(head)
            if tail:
                parts.append(f"lean vs Δ {tail}")
        else:
            parts.append(delta)
    lead = _debate_unavailable_delta_lead(h, lean=lean, delta=delta)
    if lead:
        parts.append(lead)
    lead_size = _debate_unavailable_delta_lead_size(h, lead=lead)
    if lead_size:
        parts.append(lead_size)
    raw_sides = h.get("debate_unavailable_vs_contentful_delta_lead_size_sides")
    sides = raw_sides.strip() if isinstance(raw_sides, str) else ""
    if sides:
        parts.append(f"sides {sides}")
    return parts


def append_debate_honesty_cascade(bit: str, h: dict[str, Any]) -> str:
    """Append lean · Δ · lead · size · sides when a clipped Debate glance hid them.

    Desk Overview clips to 96 chars (fold uses ``debate_honesty_cascade_parts``);
    ``/health`` stamps structured cascade meta. Host healthcheck / OpenBB
    ``Debate:`` widgets must not stay on the clipped line alone (FinRobot /
    portfolio AI / xang1234 claim honesty). No-dup when the glance already
    embeds a bit. Clip 240. Display only.
    """
    out = str(bit or "").strip()
    if not out or not isinstance(h, dict):
        return out
    for part in debate_honesty_cascade_parts(h):
        if part and part not in out:
            out += f" · {part}"
    return _clip(out, n=240)


def _realized_unreadable_vs_readable_lean(h: dict[str, Any]) -> str:
    """Severity lean when realized unreadable share already spoke.

    Realized glance line alone hid whether unreadable / readable bands
    agree — ``/health`` already stamps
    ``realized_unreadable_vs_readable_lean``. Empty/non-str quiet; refuse
    bool invent. Debate unavailable / thin-shards lean peer.
    """
    lean = h.get("realized_unreadable_vs_readable_lean")
    if not isinstance(lean, str):
        return ""
    return lean.strip()


def _realized_unreadable_vs_readable_delta(
    h: dict[str, Any], *, lean: str
) -> str:
    """Share Δ + lean vs Δ when realized lean already spoke.

    Lean alone hid unreadable%−readable% spread — ``/health`` already
    stamps ``realized_unreadable_vs_readable_delta_*`` / ``lean_vs_delta``.
    Wide|thin speaks ``Δ sev · ±Npp``; mid clash speaks lean-vs-Δ only.
    Refuse bool invent. Debate unavailable / thin-shards share-Δ peer.
    """
    if not lean:
        return ""
    parts: list[str] = []
    sev = h.get("realized_unreadable_vs_readable_delta_severity")
    if isinstance(sev, str):
        sev_s = sev.strip().casefold()
    else:
        sev_s = ""
    pp_bit = _signed_pp(h.get("realized_unreadable_vs_readable_delta_pp"))
    if sev_s in {"wide", "thin"} and pp_bit:
        parts.append(f"Δ {sev_s} · {pp_bit}")
    lvd = h.get("realized_unreadable_vs_readable_lean_vs_delta")
    if isinstance(lvd, str):
        lvd_s = lvd.strip()
        if lvd_s:
            parts.append(f"lean vs Δ {lvd_s}")
    return " · ".join(parts)


def _realized_unreadable_delta_lead(
    h: dict[str, Any], *, lean: str = "", delta: str = ""
) -> str:
    """Δ lead ownership when lean vs Δ already spoke (Debate peer).

    Realized glance line + named sides alone hid which close-evidence
    sleeve owns the spread — ``/health`` already stamps
    ``realized_unreadable_vs_readable_delta_lead``. Speak only after a
    spoken lean-vs-Δ ``align ·`` bit (structured Δ cascade preferred;
    fall back to raw ``lean_vs_delta`` when lean meta was quiet). Refuse
    bool invent on lead. portfolio AI / xang1234 after sides-only left
    ownership unlabeled on host honesty.
    """
    _ = lean  # cascade peer; Δ string already gates align
    if delta:
        if "lean vs Δ align ·" not in delta:
            return ""
    else:
        lvd = h.get("realized_unreadable_vs_readable_lean_vs_delta")
        if not isinstance(lvd, str) or "align ·" not in lvd:
            return ""
    lead = h.get("realized_unreadable_vs_readable_delta_lead")
    if isinstance(lead, bool) or not isinstance(lead, str):
        return ""
    lead_s = lead.strip().casefold()
    if lead_s not in {"unreadable", "readable"}:
        return ""
    return f"Δ lead · {lead_s}"


def _realized_unreadable_delta_lead_size(
    h: dict[str, Any], *, lead: str
) -> str:
    """Δ lead size · N× when realized ownership lead already spoke.

    Lead name / named sides alone hid louder÷quieter magnitude —
    ``/health`` already stamps
    ``realized_unreadable_vs_readable_delta_lead_size``. Quieter 0% /
    missing size stay silent. Refuse bool invent on size. portfolio AI
    count≠share + xang1234 after Δ lead left magnitude unlabeled on
    host honesty.
    """
    if not lead or "Δ lead ·" not in lead:
        return ""
    raw = h.get("realized_unreadable_vs_readable_delta_lead_size")
    if isinstance(raw, bool) or raw is None:
        return ""
    try:
        size = float(raw)
    except (TypeError, ValueError):
        return ""
    if size != size or size <= 0:  # NaN / non-positive
        return ""
    quieter = _finite_pct(
        h.get("realized_unreadable_vs_readable_delta_lead_size_quieter_pct")
    )
    if quieter is not None and quieter <= 0:
        return ""
    return f"Δ lead size · {size:g}×"


def realized_honesty_cascade_parts(h: dict[str, Any]) -> list[str]:
    """Lean · Δ · lead · size · named sides chunks for a thin realized glance.

    Same phrases as desk ``realized_unreadable_suffix`` (``Δ lead size sides``
    not a bare ``sides`` prefix) so a clipped fee-burn line can show only the
    chunks it dropped, and OpenBB table sentinels do not double-speak.
    Empty/non-dict → ``[]``. Bool invent stays inside the piece helpers.
    Display only.
    """
    if not isinstance(h, dict):
        return []
    parts: list[str] = []
    lean = _realized_unreadable_vs_readable_lean(h)
    if lean:
        parts.append(lean)
    delta = _realized_unreadable_vs_readable_delta(h, lean=lean)
    if delta:
        # Split on the lean-vs-Δ join so a clip that kept ``Δ wide · +Npp``
        # does not force that prefix into the fold again.
        marker = " · lean vs Δ "
        if marker in delta:
            head, tail = delta.split(marker, 1)
            if head:
                parts.append(head)
            if tail:
                parts.append(f"lean vs Δ {tail}")
        else:
            parts.append(delta)
    lead = _realized_unreadable_delta_lead(h, lean=lean, delta=delta)
    if lead:
        parts.append(lead)
    lead_size = _realized_unreadable_delta_lead_size(h, lead=lead)
    if lead_size:
        parts.append(lead_size)
    sides = str(
        h.get("realized_unreadable_vs_readable_delta_lead_size_sides") or ""
    ).strip()
    if isinstance(
        h.get("realized_unreadable_vs_readable_delta_lead_size_sides"), bool
    ):
        sides = ""
    if sides:
        parts.append(f"Δ lead size sides · {sides}")
    return parts


def append_realized_honesty_cascade(
    bit: str, h: dict[str, Any], *, clip_n: int | None = 240
) -> str:
    """Append lean · Δ · lead · size · sides when a thin Realized glance hid them.

    Desk Overview speaks the full cascade on Realized; the 96-char fee-burn
    line clips it (fold uses ``realized_honesty_cascade_parts``). ``/health``
    stamps structured meta. Host healthcheck clips at 240. OpenBB table
    sentinels pass ``clip_n=None`` so a complete desk suffix is not eaten
    (Debate ``append_debate_honesty_cascade`` / Positions peer; portfolio AI
    / xang1234 claim honesty). No-dup when the glance already embeds a bit.
    Display only.
    """
    out = str(bit or "").strip()
    if not out or not isinstance(h, dict):
        return out
    for part in realized_honesty_cascade_parts(h):
        if part and part not in out:
            out += f" · {part}"
    if clip_n is None:
        return out
    return _clip(out, n=clip_n)


def format_openbb_health_honesty(
    h: Any,
) -> list[tuple[str, str]]:
    """Return ``(WARN|FAIL, message)`` lines from an OpenBB ``/health`` body.

    FAIL only for unusable ledger shells. Thin trades/holdings / realized /
    dead LLM / Debate unavailable / Book live RR thin stay WARN so overnight
    ``HEALTH OK`` still means the stack is up — while friends see the honesty
    ``/health`` already stamped. All-ok / hit live RR stays quiet. Refuse
    bool invent on counts and ``live_rr_ready``.
    """
    if not isinstance(h, dict):
        return [("WARN", "openbb /health body unreadable")]

    out: list[tuple[str, str]] = []

    ledger = str(h.get("ledger_status") or "").strip().casefold()
    if ledger in {"missing", "damaged"}:
        out.append(("FAIL", f"openbb ledger_status={ledger}"))

    trades = str(h.get("trades_status") or "").strip().casefold()
    if trades in {"missing", "damaged", "thin"}:
        out.append(("WARN", f"openbb trades_status={trades}"))

    holdings = str(h.get("holdings_status") or "").strip().casefold()
    if holdings == "thin":
        skipped = _nonneg_int(h.get("holdings_skipped"))
        bit = "openbb holdings_status=thin"
        if skipped:
            bit += f" · {skipped} skipped"
        sev = str(h.get("holdings_skipped_share_severity") or "").strip()
        pct = _finite_pct(h.get("holdings_skipped_share_pct"))
        if sev and pct is not None:
            bit += f" · {sev} · {_share_pct_print(pct)}"
        elif sev:
            bit += f" · {sev}"
        elif pct is not None:
            bit += f" · {_share_pct_print(pct)}"
        vs_usable = _holdings_vs_usable(h, skipped=skipped)
        if vs_usable and vs_usable not in bit:
            bit += f" · {vs_usable}"
        lean = _holdings_skipped_vs_usable_lean(h)
        if lean and lean not in bit:
            bit += f" · {lean}"
        delta = _holdings_skipped_vs_usable_delta(h, lean=lean)
        if delta and delta not in bit:
            bit += f" · {delta}"
        lead = _holdings_skipped_vs_usable_delta_lead(
            h, lean=lean, delta=delta
        )
        if lead and lead not in bit:
            bit += f" · {lead}"
        lead_size = _holdings_skipped_vs_usable_delta_lead_size(
            h, lead=lead
        )
        if lead_size and lead_size not in bit:
            bit += f" · {lead_size}"
        sides = _holdings_skipped_sides(h)
        if sides:
            bit += f" · sides {sides}"
        # Cascade (share · vs usable · lean · Δ · lead · size · sides).
        out.append(("WARN", _clip(bit, n=240)))
    elif holdings in {"missing", "damaged"}:
        # Mirror ledger when holdings map the unusable shell (Mode A peer).
        out.append(("WARN", f"openbb holdings_status={holdings}"))

    thin_shards = str(h.get("thin_shards") or "").strip()
    # Absolute dual-shard mood already on /health; size nests deferred.
    # Refuse bool invent: only True warn flag (not truthy 1/"yes").
    # Speak lean / Δ / Δ lead from structured fields when a short mood
    # bit hid the cascade (holdings skipped-vs-usable peer; clip 240).
    if thin_shards and h.get("thin_shards_warn") is True:
        bit = f"openbb {thin_shards}"
        lean = _thin_shards_vs_ok_lean(h)
        if lean and lean not in bit:
            bit += f" · {lean}"
        delta = _thin_shards_vs_ok_delta(h, lean=lean)
        if delta and delta not in bit:
            bit += f" · {delta}"
        lead = _thin_shards_vs_ok_delta_lead(h, lean=lean, delta=delta)
        if lead and lead not in bit:
            bit += f" · {lead}"
        out.append(("WARN", _clip(bit, n=240)))

    ai_mode = str(h.get("ai_mode") or "").strip().casefold()
    unreachable = str(h.get("llm_unreachable") or "").strip()
    if unreachable and ai_mode != "off":
        fresh = str(h.get("llm_unreachable_freshness") or "").strip()
        bit = f"openbb AI unreachable · {unreachable}"
        if fresh:
            bit += f" · {fresh}"
        out.append(("WARN", _clip(bit)))
    last_timeout = str(h.get("llm_last_timeout") or "").strip()
    if last_timeout and not unreachable and ai_mode != "off":
        fresh = str(h.get("llm_last_timeout_freshness") or "").strip()
        bit = f"openbb AI last {last_timeout}"
        if fresh:
            bit += f" · {fresh}"
        out.append(("WARN", _clip(bit)))

    debate = str(h.get("debate") or "").strip()
    n_unavail = _nonneg_int(h.get("debate_unavailable"))
    if n_unavail > 0 or "unavailable" in debate.casefold():
        bit = (
            f"openbb Debate {debate}"
            if debate
            else f"openbb Debate {n_unavail} unavailable"
        )
        # Speak lean / Δ / lead / size / sides when a clipped glance hid
        # them (OpenBB Debate: widget peer via append_debate_honesty_cascade).
        out.append(("WARN", append_debate_honesty_cascade(bit, h)))

    realized_st = str(h.get("realized_status") or "").strip().casefold()
    if realized_st in {"thin", "n/a"}:
        realized = str(h.get("realized") or "").strip()
        bit = f"openbb {realized}" if realized else f"openbb realized {realized_st}"
        # Speak lean / Δ / lead / size / sides when a thin glance hid them
        # (OpenBB realized table peer via append_realized_honesty_cascade).
        out.append(("WARN", append_realized_honesty_cascade(bit, h)))

    live_rr_warn = _live_rr_thin_warn(h)
    if live_rr_warn:
        out.append(("WARN", live_rr_warn))

    return out


def _live_rr_thin_warn(h: dict[str, Any]) -> str:
    """WARN the Book live RR line when ``/health`` already named a thin lot.

    Host scripts used to print ``quiet`` while ``/health`` already stamped
    ``live RR thin``. All-ok / hit / unmarked / cost-only stay quiet. Bool
    ``live_rr_ready`` invent is refused. Display/ops only; not a gate.
    """
    if h.get("live_rr_ready") is not True:
        return ""
    raw = h.get("live_rr")
    if not isinstance(raw, str):
        return ""
    bit = raw.strip()
    if not bit or "live RR thin" not in bit:
        return ""
    return _clip(f"openbb {bit}", n=240)


def main(argv: list[str] | None = None) -> int:
    """Read ``/health`` JSON from stdin; print ``WARN|FAIL …`` lines."""
    _ = argv
    try:
        raw = sys.stdin.read()
        h = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        print("WARN openbb /health body unreadable", flush=True)
        return 0
    for level, msg in format_openbb_health_honesty(h):
        print(f"{level} {msg}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
