"""Almacén local persistente (SQLite) de memoria episódica y aprendizaje del agente."""

from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path
from typing import Any

from reparar_usb.domain import AgentStats, BeforeAfterReport, KnowledgeEntry, now_iso

DEFAULT_USB_VENDORS: dict[str, str] = {
    "0781": "SanDisk Corp.",
    "0951": "Kingston Technology",
    "090C": "Silicon Motion, Inc. (SMI Controller)",
    "13FE": "Kingston / Phison Electronics Controller",
    "058F": "Alcor Micro Corp.",
    "048D": "Integrated Technology Express (ITE)",
    "0BDA": "Realtek Semiconductor Corp.",
    "04E8": "Samsung Electronics Co., Ltd.",
    "1058": "Western Digital Technologies, Inc.",
    "0BC2": "Seagate RSS LLC",
    "8564": "Transcend Information, Inc.",
    "1B1C": "Corsair",
    "05DC": "Lexar Media, Inc.",
    "0930": "Toshiba / Kioxia",
    "154B": "PNY Technologies",
    "1F75": "Innostor Technology Corp.",
    "1E3D": "Chipsbank Microelectronics",
    "0457": "Silicon Integrated Systems",
    "125F": "A-DATA Technology Co., Ltd.",
    "174C": "ASMedia Technology Inc. (USB-SATA/NVMe Bridge)",
    "152D": "JMicron Technology Corp. (USB-SATA/NVMe Bridge)",
    "0424": "Microchip Technology / SMSC",
}


class AgentMemoryStore:
    """Gestiona la base SQLite del agente: estadísticas Bayesianas, episodios y conocimiento online."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_vendors()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS strategy_stats (
                    symptom_signature TEXT NOT NULL,
                    strategy_id TEXT NOT NULL,
                    successes INTEGER NOT NULL DEFAULT 0,
                    failures INTEGER NOT NULL DEFAULT 0,
                    alpha REAL NOT NULL DEFAULT 1.5,
                    beta REAL NOT NULL DEFAULT 1.0,
                    total_reward REAL NOT NULL DEFAULT 0.0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (symptom_signature, strategy_id)
                );

                CREATE TABLE IF NOT EXISTS episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id TEXT NOT NULL UNIQUE,
                    is_simulated INTEGER NOT NULL DEFAULT 0,
                    disk_name TEXT NOT NULL,
                    media_kind TEXT NOT NULL,
                    symptom_signature TEXT NOT NULL,
                    category TEXT NOT NULL,
                    before_health INTEGER NOT NULL,
                    after_health INTEGER NOT NULL,
                    health_delta INTEGER NOT NULL,
                    overall_success INTEGER NOT NULL,
                    hardware_fault INTEGER NOT NULL,
                    reward REAL NOT NULL,
                    learning_note TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS online_knowledge (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    symptom_signature TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    recommended_strategy TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    verified_commands_json TEXT NOT NULL,
                    fetched_at TEXT NOT NULL,
                    UNIQUE(topic, source_url)
                );

                CREATE TABLE IF NOT EXISTS usb_vendors (
                    vid TEXT PRIMARY KEY,
                    vendor_name TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def _seed_vendors(self) -> None:
        stamp = now_iso()
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO usb_vendors (vid, vendor_name, updated_at) VALUES (?, ?, ?)",
                [(vid.upper(), name, stamp) for vid, name in DEFAULT_USB_VENDORS.items()],
            )

    def upsert_usb_vendors(self, mapping: dict[str, str]) -> int:
        if not mapping:
            return 0
        stamp = now_iso()
        rows = [(vid.upper(), name.strip(), stamp) for vid, name in mapping.items() if vid and name.strip()]
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO usb_vendors (vid, vendor_name, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(vid) DO UPDATE SET vendor_name = excluded.vendor_name, updated_at = excluded.updated_at
                """,
                rows,
            )
        return len(rows)

    def lookup_vendor(self, vid_pid: str) -> str | None:
        if not vid_pid or "VID_" not in vid_pid.upper():
            return None
        try:
            vid = vid_pid.upper().split("VID_")[1][:4]
        except IndexError:
            return None
        with self._connect() as conn:
            row = conn.execute("SELECT vendor_name FROM usb_vendors WHERE vid = ?", (vid,)).fetchone()
            return str(row["vendor_name"]) if row else None

    def record_strategy_feedback(
        self,
        symptom_signature: str,
        strategy_id: str,
        success: bool,
        reward: float,
    ) -> None:
        stamp = now_iso()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT successes, failures, alpha, beta, total_reward FROM strategy_stats "
                "WHERE symptom_signature = ? AND strategy_id = ?",
                (symptom_signature, strategy_id),
            ).fetchone()
            if row is None:
                succ = 1 if success else 0
                fail = 0 if success else 1
                alpha = 1.5 + (max(0.2, reward) if success else 0.0)
                beta = 1.0 + (0.0 if success else 1.0)
                conn.execute(
                    """
                    INSERT INTO strategy_stats
                    (symptom_signature, strategy_id, successes, failures, alpha, beta, total_reward, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (symptom_signature, strategy_id, succ, fail, alpha, beta, reward, stamp),
                )
            else:
                succ = int(row["successes"]) + (1 if success else 0)
                fail = int(row["failures"]) + (0 if success else 1)
                alpha = float(row["alpha"]) + (max(0.2, reward) if success else 0.0)
                beta = float(row["beta"]) + (0.0 if success else 1.0)
                total_r = float(row["total_reward"]) + reward
                conn.execute(
                    """
                    UPDATE strategy_stats
                    SET successes = ?, failures = ?, alpha = ?, beta = ?, total_reward = ?, updated_at = ?
                    WHERE symptom_signature = ? AND strategy_id = ?
                    """,
                    (succ, fail, alpha, beta, total_r, stamp, symptom_signature, strategy_id),
                )

    def get_strategy_score(self, symptom_signature: str, strategy_id: str) -> tuple[float, int]:
        """Devuelve (probabilidad_estimada_bayesiana, casos_observados)."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT successes, failures, alpha, beta FROM strategy_stats "
                "WHERE symptom_signature = ? AND strategy_id = ?",
                (symptom_signature, strategy_id),
            ).fetchone()
            if row is not None:
                obs = int(row["successes"]) + int(row["failures"])
                mean = float(row["alpha"]) / max(0.01, float(row["alpha"]) + float(row["beta"]))
                return round(mean, 3), obs

            # Fallback por similitud de síntomas ignorando tipo de medio
            symptom_tail = symptom_signature.split("|")[-1]
            rows = conn.execute(
                "SELECT successes, failures, alpha, beta FROM strategy_stats "
                "WHERE symptom_signature LIKE ? AND strategy_id = ?",
                (f"%|{symptom_tail}", strategy_id),
            ).fetchall()
            if rows:
                tot_a = sum(float(r["alpha"]) for r in rows)
                tot_b = sum(float(r["beta"]) for r in rows)
                obs = sum(int(r["successes"]) + int(r["failures"]) for r in rows)
                return round(tot_a / max(0.01, tot_a + tot_b), 3), obs

            return 0.65, 0

    def get_signature_experience_count(self, symptom_signature: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM episodes WHERE symptom_signature = ?",
                (symptom_signature,),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def save_episode(self, report: BeforeAfterReport, is_simulated: bool = False) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO episodes (
                    report_id, is_simulated, disk_name, media_kind, symptom_signature,
                    category, before_health, after_health, health_delta,
                    overall_success, hardware_fault, reward, learning_note, report_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.report_id,
                    1 if is_simulated else 0,
                    report.before.friendly_name,
                    report.before.media_kind.value,
                    report.diagnosis.symptom_signature,
                    report.diagnosis.category.value,
                    report.before.health_score,
                    report.after.health_score,
                    report.health_delta,
                    1 if report.overall_success else 0,
                    1 if report.hardware_fault_confirmed else 0,
                    report.reward_score,
                    report.agent_learning_note,
                    json.dumps(report.to_dict(), ensure_ascii=False),
                    report.created_at,
                ),
            )

    def save_online_knowledge(self, entry: KnowledgeEntry) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO online_knowledge (
                    topic, symptom_signature, source_name, source_url,
                    recommended_strategy, summary, verified_commands_json, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(topic, source_url) DO UPDATE SET
                    symptom_signature = excluded.symptom_signature,
                    recommended_strategy = excluded.recommended_strategy,
                    summary = excluded.summary,
                    verified_commands_json = excluded.verified_commands_json,
                    fetched_at = excluded.fetched_at
                """,
                (
                    entry.topic,
                    entry.symptom_signature,
                    entry.source_name,
                    entry.source_url,
                    entry.recommended_strategy,
                    entry.summary,
                    json.dumps(entry.verified_commands, ensure_ascii=False),
                    entry.fetched_at,
                ),
            )

    def find_online_knowledge(self, symptom_signature: str, limit: int = 5) -> list[KnowledgeEntry]:
        tail = symptom_signature.split("|")[-1]
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM online_knowledge
                WHERE symptom_signature = ? OR symptom_signature LIKE ? OR symptom_signature = 'general'
                ORDER BY fetched_at DESC LIMIT ?
                """,
                (symptom_signature, f"%{tail}%", limit),
            ).fetchall()
        return [
            KnowledgeEntry(
                topic=str(r["topic"]),
                symptom_signature=str(r["symptom_signature"]),
                source_name=str(r["source_name"]),
                source_url=str(r["source_url"]),
                recommended_strategy=str(r["recommended_strategy"]),
                summary=str(r["summary"]),
                verified_commands=json.loads(r["verified_commands_json"] or "[]"),
                fetched_at=str(r["fetched_at"]),
            )
            for r in rows
        ]

    def list_recent_episodes(self, limit: int = 30, include_simulated: bool = False) -> list[dict[str, Any]]:
        query = (
            "SELECT * FROM episodes "
            + ("" if include_simulated else "WHERE is_simulated = 0 ")
            + "ORDER BY id DESC LIMIT ?"
        )
        with self._connect() as conn:
            rows = conn.execute(query, (limit,)).fetchall()
        return [dict(r) for r in rows]

    def list_top_learned_strategies(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT symptom_signature, strategy_id, successes, failures,
                       ROUND(alpha / (alpha + beta), 3) AS prob, updated_at
                FROM strategy_stats
                ORDER BY (successes + failures) DESC, prob DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_stats(self) -> AgentStats:
        with self._connect() as conn:
            ep = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN is_simulated = 0 THEN 1 ELSE 0 END) AS real_cnt,
                    SUM(CASE WHEN is_simulated = 1 THEN 1 ELSE 0 END) AS sim_cnt,
                    SUM(CASE WHEN overall_success = 1 THEN 1 ELSE 0 END) AS succ_cnt
                FROM episodes
                """
            ).fetchone()
            sigs = conn.execute("SELECT COUNT(DISTINCT symptom_signature) AS c FROM strategy_stats").fetchone()
            okn = conn.execute("SELECT COUNT(*) AS c FROM online_knowledge").fetchone()
            vnd = conn.execute("SELECT COUNT(*) AS c FROM usb_vendors").fetchone()

        total = int(ep["total"] or 0)
        real_cnt = int(ep["real_cnt"] or 0)
        sim_cnt = int(ep["sim_cnt"] or 0)
        succ = int(ep["succ_cnt"] or 0)
        rate = round((succ / total) * 100, 1) if total > 0 else 0.0

        # Nivel progresivo del agente
        weighted_exp = real_cnt * 3 + sim_cnt + int(okn["c"] or 0) * 2
        if weighted_exp >= 150:
            level = "Maestro Especialista"
        elif weighted_exp >= 60:
            level = "Técnico Senior"
        elif weighted_exp >= 20:
            level = "Técnico Intermedio"
        elif weighted_exp > 0:
            level = "Técnico Junior"
        else:
            level = "Aprendiz Inicial"

        return AgentStats(
            total_episodes=total,
            real_episodes=real_cnt,
            simulated_episodes=sim_cnt,
            success_rate=rate,
            known_signatures=int(sigs["c"] or 0),
            online_knowledge_count=int(okn["c"] or 0),
            usb_vendors_cached=int(vnd["c"] or 0),
            experience_level=level,
        )

    def ucb_score(self, symptom_signature: str, strategy_id: str, total_trials: int) -> float:
        """Cálculo Upper Confidence Bound para balancear exploración y explotación en entrenamiento."""
        prob, obs = self.get_strategy_score(symptom_signature, strategy_id)
        exploration = math.sqrt(2.0 * math.log(max(2, total_trials + 1)) / max(1, obs))
        return round(prob + 0.25 * exploration, 4)
