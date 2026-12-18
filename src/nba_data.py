"""
NBA 資料層：抓取（有限重試）→ 統一 JSON → 35 項驗證 → 本地快取。

由 Phase 1 驗證腳本整理而來；網頁、CLI 與測試腳本共用這個模組。
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path

import pandas as pd
import requests
from nba_api.stats.endpoints import (
    boxscoresummaryv3,
    boxscoretraditionalv3,
    scoreboardv3,
)

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"

TIMEOUT = 30
MAX_ATTEMPTS = 2
REQUEST_INTERVAL = 1.5
# 驗證未通過的比賽，超過這個時間才重新抓取（避免反覆請求）
RETRY_INVALID_AFTER = timedelta(hours=1)

request_log: list[dict] = []


# --------------------------------------------------------------------------- #
# HTTP 包裝：有限次數重試 + 錯誤紀錄
# --------------------------------------------------------------------------- #
def call_endpoint(endpoint_cls, label: str, **params):
    last_err = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        t0 = time.time()
        entry = {"endpoint": endpoint_cls.__name__, "label": label,
                 "params": params, "attempt": attempt}
        try:
            ep = endpoint_cls(timeout=TIMEOUT, **params)
            entry.update(ok=True, seconds=round(time.time() - t0, 2),
                         http_status=getattr(ep.nba_response, "_status_code", None))
            request_log.append(entry)
            time.sleep(REQUEST_INTERVAL)
            return ep
        except requests.exceptions.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            entry.update(ok=False, error_type="HTTPError", http_status=status, error=str(e))
            last_err = e
        except requests.exceptions.Timeout as e:
            entry.update(ok=False, error_type="Timeout", error=str(e))
            last_err = e
        except Exception as e:  # JSON 解析失敗、連線錯誤等
            entry.update(ok=False, error_type=type(e).__name__, error=str(e)[:300])
            last_err = e
        entry["seconds"] = round(time.time() - t0, 2)
        request_log.append(entry)
        print(f"  [WARN] {label} attempt {attempt} failed: {entry.get('error_type')} {entry.get('error','')[:120]}")
        # 403/429 屬存取限制，不重試，避免加重負擔
        if entry.get("http_status") in (403, 429):
            break
        time.sleep(3)
    raise RuntimeError(f"{label} failed after {MAX_ATTEMPTS} attempts: {last_err}")


def frames(ep) -> dict[str, pd.DataFrame]:
    """依 endpoint 的 expected_data 名稱對應 DataFrame（不假設欄位名稱）"""
    return dict(zip(ep.expected_data.keys(), ep.get_data_frames()))


def save_raw(ep, name: str):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / name).write_text(json.dumps(ep.get_dict(), ensure_ascii=False, indent=2))


def to_native(v):
    if pd.isna(v):
        return None
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and v.is_integer() and not isinstance(v, bool):
        return int(v)
    return v


def minutes_to_float(m) -> float:
    """V3 minutes 格式為 'MM:SS'，未上場為空字串"""
    if not m or not isinstance(m, str):
        return 0.0
    if ":" in m:
        mm, ss = m.split(":")
        return round(int(mm) + int(ss) / 60, 2)
    return float(m)


# --------------------------------------------------------------------------- #
# Step 2-3~2-5：Summary + Traditional box score → 統一 JSON
# --------------------------------------------------------------------------- #
TEAM_FIELDS = {
    "points": "points", "rebounds": "reboundsTotal",
    "offensive_rebounds": "reboundsOffensive", "defensive_rebounds": "reboundsDefensive",
    "assists": "assists", "steals": "steals", "blocks": "blocks",
    "turnovers": "turnovers", "personal_fouls": "foulsPersonal",
    "fgm": "fieldGoalsMade", "fga": "fieldGoalsAttempted", "fg_pct": "fieldGoalsPercentage",
    "fg3m": "threePointersMade", "fg3a": "threePointersAttempted", "fg3_pct": "threePointersPercentage",
    "ftm": "freeThrowsMade", "fta": "freeThrowsAttempted", "ft_pct": "freeThrowsPercentage",
}
OTHER_FIELDS = {
    "points_in_paint": "pointsInThePaint", "second_chance_points": "pointsSecondChance",
    "fast_break_points": "pointsFastBreak", "points_off_turnovers": "pointsFromTurnovers",
    "bench_points": "benchPoints", "biggest_lead": "biggestLead",
    "lead_changes": "leadChanges", "times_tied": "timesTied",
}


def build_game(game_id: str) -> dict:
    print(f"[Game] {game_id}")
    summ = call_endpoint(boxscoresummaryv3.BoxScoreSummaryV3, f"summary {game_id}", game_id=game_id)
    save_raw(summ, f"{game_id}_boxscoresummaryv3.json")
    trad = call_endpoint(boxscoretraditionalv3.BoxScoreTraditionalV3, f"traditional {game_id}", game_id=game_id)
    save_raw(trad, f"{game_id}_boxscoretraditionalv3.json")

    s, t = frames(summ), frames(trad)
    gs, gi, arena = s["GameSummary"].iloc[0], s["GameInfo"].iloc[0], s["ArenaInfo"].iloc[0]
    home_id, away_id = int(gs["homeTeamId"]), int(gs["awayTeamId"])

    # 逐節比分：從原始 JSON 讀取（DataFrame 只展開 4 節，延長賽需由原始資料取得）
    raw_summary = summ.get_dict()["boxScoreSummary"]
    periods_raw = {
        raw_summary["homeTeam"]["teamId"]: raw_summary["homeTeam"].get("periods", []),
        raw_summary["awayTeam"]["teamId"]: raw_summary["awayTeam"].get("periods", []),
    }

    line = s["LineScore"].set_index("teamId")
    other = s["OtherStats"].set_index("teamId")
    ts = t["TeamStats"].set_index("teamId")
    sb_bench = t["TeamStarterBenchStats"]

    teams = {}
    for tid, side in ((home_id, "home"), (away_id, "away")):
        row = ts.loc[tid]
        team = {
            "team_id": tid, "side": side,
            "city": row["teamCity"], "name": row["teamName"], "tricode": row["teamTricode"],
            "record_after_game": f"{int(line.loc[tid, 'teamWins'])}-{int(line.loc[tid, 'teamLosses'])}",
            "score_by_period": [
                {"period": p.get("period"), "type": p.get("periodType"), "score": p.get("score")}
                for p in periods_raw.get(tid, [])
            ],
            "stats": {k: to_native(row[v]) for k, v in TEAM_FIELDS.items()},
            "other_stats": {k: to_native(other.loc[tid, v]) for k, v in OTHER_FIELDS.items()
                            if v in other.columns},
        }
        bench = sb_bench[(sb_bench["teamId"] == tid) & (sb_bench["startersBench"] == "Bench")]
        if not bench.empty:
            team["other_stats"]["bench_points_from_boxscore"] = to_native(bench.iloc[0]["points"])
        teams[side] = team

    players = []
    for _, p in t["PlayerStats"].iterrows():
        mins = minutes_to_float(p["minutes"])
        players.append({
            "person_id": int(p["personId"]),
            "name": f"{p['firstName']} {p['familyName']}".strip(),
            "team_tricode": p["teamTricode"],
            "team_id": int(p["teamId"]),
            "starter": bool(p["position"]),
            "position": p["position"] or None,
            "minutes": mins,
            "played": mins > 0,
            "dnp_reason": (p["comment"] or None) if mins == 0 else None,
            "points": to_native(p["points"]), "rebounds": to_native(p["reboundsTotal"]),
            "assists": to_native(p["assists"]), "fg3m": to_native(p["threePointersMade"]),
            "fg3a": to_native(p["threePointersAttempted"]),
            "fgm": to_native(p["fieldGoalsMade"]), "fga": to_native(p["fieldGoalsAttempted"]),
            "ftm": to_native(p["freeThrowsMade"]), "fta": to_native(p["freeThrowsAttempted"]),
            "steals": to_native(p["steals"]), "blocks": to_native(p["blocks"]),
            "turnovers": to_native(p["turnovers"]), "plus_minus": to_native(p["plusMinusPoints"]),
        })

    h, a = teams["home"], teams["away"]
    hp, ap = h["stats"]["points"], a["stats"]["points"]
    winner, loser = (h, a) if hp > ap else (a, h)
    n_periods = int(gs["period"])

    game = {
        "schema_version": "1.0",
        "source": {
            "library": f"nba_api {version('nba_api')}",
            "endpoints": ["ScoreboardV3", "BoxScoreSummaryV3", "BoxScoreTraditionalV3"],
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        "game": {
            "game_id": game_id,
            "season": f"20{game_id[3:5]}-{int(game_id[3:5]) + 1:02d}",
            "season_type": {"2": "Regular Season", "4": "Playoffs"}.get(game_id[2], game_id[2]),
            "game_date": str(gi["gameDate"])[:10],
            "game_time_utc": gs["gameTimeUTC"],
            "status": gs["gameStatusText"],
            "periods": n_periods,
            "overtime": n_periods > 4,
            "arena": f"{arena['arenaName']}, {arena['arenaCity']}",
            "attendance": to_native(gi["attendance"]),
        },
        "result": {
            "home_team": h["tricode"], "away_team": a["tricode"],
            "home_score": hp, "away_score": ap,
            "winner": winner["tricode"], "loser": loser["tricode"],
            "margin": abs(hp - ap),
            "final_score_text": f"{a['tricode']} {ap} @ {h['tricode']} {hp}",
        },
        "teams": teams,
        "players": players,
    }
    game["validation"] = validate(game, line)
    return game


# --------------------------------------------------------------------------- #
# Step 3：完整性驗證
# --------------------------------------------------------------------------- #
def validate(g: dict, line: pd.DataFrame) -> dict:
    checks = {}
    required_team = ["points", "rebounds", "assists", "turnovers", "fg_pct", "fg3_pct"]
    required_player = ["name", "team_tricode", "points", "rebounds", "assists", "fg3m"]

    for side, team in g["teams"].items():
        st = team["stats"]
        tid = team["team_id"]
        ps = [p for p in g["players"] if p["team_id"] == tid]
        played = [p for p in ps if p["played"]]
        checks[f"{side}_required_team_fields_present"] = all(st.get(k) is not None for k in required_team)
        checks[f"{side}_player_points_sum_eq_team"] = sum(p["points"] for p in ps) == st["points"]
        checks[f"{side}_player_reb_sum_eq_team_or_less"] = sum(p["rebounds"] for p in ps) <= st["rebounds"]
        checks[f"{side}_player_ast_sum_eq_team"] = sum(p["assists"] for p in ps) == st["assists"]
        checks[f"{side}_player_3pm_sum_eq_team"] = sum(p["fg3m"] for p in ps) == st["fg3m"]
        checks[f"{side}_points_formula"] = 2 * st["fgm"] + st["fg3m"] + st["ftm"] == st["points"]
        checks[f"{side}_fg_pct_consistent"] = abs(st["fgm"] / st["fga"] - st["fg_pct"]) < 0.001
        checks[f"{side}_fg3_pct_consistent"] = abs(st["fg3m"] / st["fg3a"] - st["fg3_pct"]) < 0.001
        checks[f"{side}_reb_eq_oreb_plus_dreb"] = st["offensive_rebounds"] + st["defensive_rebounds"] == st["rebounds"]
        checks[f"{side}_score_eq_linescore"] = int(line.loc[tid, "score"]) == st["points"]
        periods_sum = sum(p["score"] or 0 for p in team["score_by_period"])
        checks[f"{side}_period_scores_sum_eq_final"] = periods_sum == st["points"]
        checks[f"{side}_period_count_matches"] = len(team["score_by_period"]) == g["game"]["periods"]
        checks[f"{side}_players_reasonable_count"] = 8 <= len(ps) <= 20 and 5 <= len(played)
        checks[f"{side}_five_starters"] = sum(p["starter"] for p in ps) == 5
        checks[f"{side}_required_player_fields_present"] = all(
            p.get(k) is not None for p in ps for k in required_player)
        checks[f"{side}_team_score_in_plausible_range"] = 60 <= st["points"] <= 190

    r = g["result"]
    checks["winner_has_higher_score"] = (
        max(r["home_score"], r["away_score"]) ==
        (r["home_score"] if r["winner"] == r["home_team"] else r["away_score"]))
    checks["no_tie"] = r["home_score"] != r["away_score"]
    checks["status_final"] = str(g["game"]["status"]).startswith("Final")
    failed = [k for k, v in checks.items() if not v]
    return {"all_passed": not failed, "failed": failed, "checks": checks}


# --------------------------------------------------------------------------- #
# 快取優先的存取介面（網頁與 CLI 使用）
# --------------------------------------------------------------------------- #
def is_offline() -> bool:
    """NBA_OFFLINE=1 時只用本地資料，用來測試備援"""
    return os.getenv("NBA_OFFLINE") == "1"


def _parse_scoreboard(raw: dict) -> tuple[list[dict], bool]:
    """回傳 (已結束的比賽, 當日是否全部結束)。gameStatus 3 = Final"""
    games = raw["scoreboard"]["games"]
    finals = [{
        "game_id": g["gameId"],
        "away": g["awayTeam"]["teamTricode"], "away_score": g["awayTeam"]["score"],
        "home": g["homeTeam"]["teamTricode"], "home_score": g["homeTeam"]["score"],
        "overtime": g["period"] > 4,
    } for g in games if g["gameStatus"] == 3]
    return finals, bool(games) and len(finals) == len(games)


def get_games_for_date(date: str) -> dict:
    """回傳 {"games": [...], "source": "cache" | "api" | "fallback", "error": str | None}"""
    path = RAW_DIR / f"scoreboard_{date}.json"
    cached, complete = _parse_scoreboard(json.loads(path.read_text())) if path.exists() else ([], False)
    if complete:
        return {"games": cached, "source": "cache", "error": None}

    error = "離線模式"
    if not is_offline():
        try:
            sb = call_endpoint(scoreboardv3.ScoreboardV3, f"scoreboard {date}", game_date=date)
            games, _ = _parse_scoreboard(sb.get_dict())
            save_raw(sb, path.name)
            return {"games": games, "source": "api", "error": None}
        except Exception as e:
            error = str(e)
    # 備援：只列出本地真的有 Box Score 的比賽
    local = [g for g in list_cached_games() if g["date"] == date]
    return {"games": local, "source": "fallback", "error": error}


def list_cached_games() -> list[dict]:
    out = []
    for p in sorted(PROC_DIR.glob("*.json")):
        g = json.loads(p.read_text())
        r = g["result"]
        out.append({
            "game_id": g["game"]["game_id"], "date": g["game"]["game_date"],
            "away": r["away_team"], "away_score": r["away_score"],
            "home": r["home_team"], "home_score": r["home_score"],
            "overtime": g["game"]["overtime"], "valid": g["validation"]["all_passed"],
        })
    return out


def load_game(game_id: str) -> dict:
    """先讀本地；沒有資料、或先前驗證未通過且已過一段時間，才呼叫 API"""
    path = PROC_DIR / f"{game_id}.json"
    cached = json.loads(path.read_text()) if path.exists() else None
    if cached:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(cached["source"]["fetched_at"])
        if cached["validation"]["all_passed"] or is_offline() or age < RETRY_INVALID_AFTER:
            return cached
    elif is_offline():
        raise RuntimeError("離線模式下沒有這場比賽的資料")
    try:
        game = build_game(game_id)
    except Exception:
        if cached:
            return cached
        raise
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(game, ensure_ascii=False, indent=2))
    return game
