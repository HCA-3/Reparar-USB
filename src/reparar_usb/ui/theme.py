"""Estilos modernos y limpios (QSS) para Reparar-USB."""

from __future__ import annotations

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #f4f7fb;
    color: #0f172a;
    font-family: "Segoe UI", "Inter", Arial, sans-serif;
    font-size: 13px;
}

QFrame#HeaderBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e2e8f0;
}

QFrame#Sidebar {
    background-color: #ffffff;
    border-right: 1px solid #e2e8f0;
}

QFrame#Card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}

QFrame#AlertInfo {
    background-color: #eff6ff;
    border: 1px solid #bfdbfe;
    border-radius: 10px;
}

QFrame#AlertWarn {
    background-color: #fffbeb;
    border: 1px solid #fde68a;
    border-radius: 10px;
}

QFrame#AlertDanger {
    background-color: #fef2f2;
    border: 1px solid #fecaca;
    border-radius: 10px;
}

QFrame#AlertSuccess {
    background-color: #f0fdf4;
    border: 1px solid #bbf7d0;
    border-radius: 10px;
}

QLabel#TitleLarge {
    font-size: 20px;
    font-weight: 700;
    color: #0f172a;
    background: transparent;
}

QLabel#SectionTitle {
    font-size: 15px;
    font-weight: 700;
    color: #0f172a;
    background: transparent;
}

QLabel#Muted {
    color: #64748b;
    font-size: 12px;
    background: transparent;
}

QLabel#PillOk {
    background-color: #dcfce7;
    color: #166534;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 11px;
}

QLabel#PillWarn {
    background-color: #fef3c7;
    color: #92400e;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 11px;
}

QLabel#PillDanger {
    background-color: #fee2e2;
    color: #991b1b;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 11px;
}

QLabel#PillInfo {
    background-color: #dbeafe;
    color: #1e40af;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 700;
    font-size: 11px;
}

QPushButton {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #f8fafc;
    border-color: #94a3b8;
}

QPushButton:disabled {
    background-color: #f1f5f9;
    color: #94a3b8;
    border-color: #e2e8f0;
}

QPushButton#PrimaryBtn {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    padding: 10px 18px;
    font-size: 13px;
}

QPushButton#PrimaryBtn:hover {
    background-color: #1d4ed8;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #93c5fd;
    color: #f8fafc;
}

QPushButton#SuccessBtn {
    background-color: #16a34a;
    color: #ffffff;
    border: none;
    padding: 9px 16px;
}

QPushButton#SuccessBtn:hover {
    background-color: #15803d;
}

QListWidget {
    background-color: #ffffff;
    border: none;
    outline: none;
}

QListWidget::item {
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    margin: 4px 4px;
    padding: 10px 12px;
    background-color: #f8fafc;
}

QListWidget::item:selected {
    background-color: #eff6ff;
    border: 2px solid #2563eb;
    color: #0f172a;
}

QListWidget::item:hover:!selected {
    background-color: #f1f5f9;
}

QTabWidget::pane {
    border: none;
    background: transparent;
}

QTabBar::tab {
    background: #e2e8f0;
    color: #334155;
    padding: 9px 18px;
    margin-right: 6px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background: #ffffff;
    color: #2563eb;
    border: 1px solid #e2e8f0;
    border-bottom: 2px solid #2563eb;
}

QTableWidget {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    gridline-color: #f1f5f9;
}

QHeaderView::section {
    background-color: #f1f5f9;
    color: #334155;
    padding: 7px 10px;
    border: none;
    border-bottom: 1px solid #e2e8f0;
    font-weight: 700;
}

QPlainTextEdit {
    background-color: #0f172a;
    color: #e2e8f0;
    border-radius: 8px;
    padding: 8px;
    font-family: "Consolas", "Cascadia Code", monospace;
    font-size: 12px;
}

QProgressBar {
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    background-color: #e2e8f0;
    min-height: 18px;
    text-align: center;
    font-weight: 700;
    color: #0f172a;
}

QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 7px;
}
"""
