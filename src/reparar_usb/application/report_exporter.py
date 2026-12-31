"""Exportador de reportes visuales Antes vs. Después en HTML autónomo."""

from __future__ import annotations

import html
from pathlib import Path

from reparar_usb.domain import BeforeAfterReport


def _badge_color(score: int) -> str:
    if score >= 80:
        return "#16a34a"
    if score >= 50:
        return "#d97706"
    return "#dc2626"


def export_before_after_html(report: BeforeAfterReport, output_dir: Path) -> Path:
    """Genera un archivo HTML limpio y compartible con la comparativa Antes/Después."""
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"reporte_{report.report_id}.html"

    before = report.before
    after = report.after
    delta_sign = "+" if report.health_delta >= 0 else ""

    rows_html = []
    comparisons = [
        ("Puntaje de Salud", f"{before.health_score}%", f"{after.health_score}%"),
        ("Estado Operacional", before.operational_status, after.operational_status),
        ("Letra Asignada", f"{before.drive_letter}:" if before.drive_letter else "Sin letra", f"{after.drive_letter}:" if after.drive_letter else "Sin letra"),
        ("Sistema de Archivos", before.file_system or "RAW / Ninguno", after.file_system or "RAW / Ninguno"),
        ("Estilo de Partición", before.partition_style, after.partition_style),
        ("Capacidad Total", f"{before.size_gb} GB", f"{after.size_gb} GB"),
        ("Espacio Libre", f"{before.free_gb} GB", f"{after.free_gb} GB"),
        ("Solo Lectura (ReadOnly)", "Sí" if before.is_readonly else "No", "Sí" if after.is_readonly else "No"),
        ("Lectura / Escritura", f"{'OK' if before.readable else 'Fallo'} / {'OK' if before.writable else 'Fallo'}", f"{'OK' if after.readable else 'Fallo'} / {'OK' if after.writable else 'Fallo'}"),
        ("Virus Accesos Directos", "Detectado" if before.has_hidden_shortcut_malware else "Limpio", "Detectado" if after.has_hidden_shortcut_malware else "Limpio"),
        ("Velocidad Lectura / Escritura", f"{before.read_speed_mb_s} / {before.write_speed_mb_s} MB/s", f"{after.read_speed_mb_s} / {after.write_speed_mb_s} MB/s"),
    ]

    for label, val_b, val_a in comparisons:
        rows_html.append(
            f"<tr><td><strong>{html.escape(label)}</strong></td>"
            f"<td>{html.escape(val_b)}</td>"
            f"<td>{html.escape(val_a)}</td></tr>"
        )

    steps_html = []
    for st in report.steps:
        steps_html.append(
            f"<li><strong>[{html.escape(st.status.value.upper())}]</strong> "
            f"{html.escape(st.title)} — {html.escape(st.message)} "
            f"<span class='muted'>({st.duration_sec}s)</span></li>"
        )

    verdict = (
        "REPARACIÓN EXITOSA"
        if report.overall_success
        else ("DAÑO FÍSICO DE HARDWARE CONFIRMADO" if report.hardware_fault_confirmed else "REPARACIÓN PARCIAL / REQUIERE REVISIÓN")
    )
    verdict_bg = "#16a34a" if report.overall_success else ("#dc2626" if report.hardware_fault_confirmed else "#d97706")

    doc = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Reporte Antes y Después — {html.escape(report.report_id)}</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #f4f6fb; color: #1e293b; margin: 0; padding: 28px; }}
  .wrap {{ max-width: 960px; margin: 0 auto; background: #fff; border-radius: 14px; padding: 28px 34px; box-shadow: 0 8px 28px rgba(15,23,42,.08); }}
  h1 {{ margin: 0 0 6px; font-size: 24px; }}
  .muted {{ color: #64748b; font-size: 13px; }}
  .verdict {{ display: inline-block; margin-top: 10px; padding: 6px 14px; border-radius: 999px; color: #fff; font-weight: 700; font-size: 13px; background: {verdict_bg}; }}
  .cards {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin: 22px 0; }}
  .card {{ border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px; background: #f8fafc; }}
  .score {{ font-size: 38px; font-weight: 800; margin: 6px 0; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
  th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid #e2e8f0; font-size: 14px; }}
  th {{ background: #f1f5f9; color: #334155; }}
  .box {{ margin-top: 18px; padding: 14px 16px; background: #eff6ff; border-left: 4px solid #2563eb; border-radius: 8px; }}
  ul {{ padding-left: 20px; line-height: 1.6; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Reporte de Diagnóstico y Reparación — Antes vs. Después</h1>
  <div class="muted">ID: {html.escape(report.report_id)} | Fecha: {html.escape(report.created_at)} | Dispositivo: {html.escape(before.friendly_name)} ({html.escape(before.media_kind.value)})</div>
  <div class="verdict">{html.escape(verdict)} ({delta_sign}{report.health_delta} pts de salud)</div>

  <div class="cards">
    <div class="card">
      <div class="muted">ESTADO ANTES</div>
      <div class="score" style="color: {_badge_color(before.health_score)}">{before.health_score}%</div>
      <div>{html.escape('; '.join(before.issues_detected) or 'Sin incidencias')}</div>
    </div>
    <div class="card">
      <div class="muted">ESTADO DESPUÉS</div>
      <div class="score" style="color: {_badge_color(after.health_score)}">{after.health_score}%</div>
      <div>{html.escape('; '.join(after.issues_detected) or 'Memoria sana y operativa')}</div>
    </div>
  </div>

  <h2>Comparativa Detallada</h2>
  <table>
    <thead><tr><th>Parámetro</th><th>Antes</th><th>Después</th></tr></thead>
    <tbody>{''.join(rows_html)}</tbody>
  </table>

  <h2>Acciones Ejecutadas</h2>
  <ul>{''.join(steps_html) or '<li>No se requirieron acciones.</li>'}</ul>

  <div class="box">
    <strong>Diagnóstico del Agente:</strong> {html.escape(report.diagnosis.summary)}<br>
    <strong>Autoaprendizaje:</strong> {html.escape(report.agent_learning_note)}<br>
    {"<strong>Respaldo previo:</strong> " + html.escape(report.backup_path) if report.backup_path else ""}
  </div>
</div>
</body>
</html>
"""
    out_path.write_text(doc, encoding="utf-8")
    return out_path
