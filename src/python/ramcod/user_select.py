"""
ramcod/user_select.py
──────────────────────
Startup user selection screen shown before MainWindow.
Author : Alonso Martin Diez - Biomedical Engineering - UEM 2026
"""
from __future__ import annotations
import os

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QListWidget, QListWidgetItem,
    QWidget, QGraphicsDropShadowEffect,
)
from PyQt5.QtCore  import Qt, QSize
from PyQt5.QtGui   import QFont, QColor, QPainter, QBrush, QLinearGradient

from ramcod.gui_constants import PAL, APP_NAME, APP_SUBTITLE
from ramcod.user_session  import UserSession
from ramcod import profiles as profile_store
from ramcod.gui_constants import PROFILES_DIR


class AvatarCircle(QWidget):
    """Draws a coloured circle with an initial letter."""
    def __init__(self, letter="?", size=80, parent=None):
        super().__init__(parent)
        self.letter = letter
        self.setFixedSize(size, size)

    def set_letter(self, l: str):
        self.letter = l.upper() if l else "?"
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # Gradient circle
        grad = QLinearGradient(0, 0, self.width(), self.height())
        grad.setColorAt(0, QColor(PAL["accent"]))
        grad.setColorAt(1, QColor(PAL["accent2"]))
        p.setBrush(QBrush(grad))
        p.setPen(Qt.NoPen)
        p.drawEllipse(2, 2, self.width()-4, self.height()-4)
        # Letter
        p.setPen(QColor("#070F18"))
        font = QFont("Consolas", self.width()//3, QFont.Bold)
        p.setFont(font)
        p.drawText(self.rect(), Qt.AlignCenter, self.letter)


class UserSelectDialog(QDialog):
    """
    Full-screen startup dialog.
    Shows existing profiles as selectable cards + option to type a new name.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setModal(True)
        self.setMinimumSize(500, 560)
        self.setStyleSheet(f"""
            QDialog {{
                background: {PAL['dark']};
                border: 1px solid {PAL['border']};
                border-radius: 12px;
            }}
        """)
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        lay.setSpacing(20)
        lay.setContentsMargins(40, 36, 40, 36)

        # ── Logo area ──────────────────────────────────────────────
        logo = QLabel(APP_NAME)
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(
            f"font-size: 36px; font-weight: bold; color: {PAL['accent']};"
            f" font-family: 'Consolas', monospace; letter-spacing: 8px;"
        )
        sub = QLabel(APP_SUBTITLE)
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet(
            f"font-size: 12px; color: {PAL['text_sec']};"
            f" font-family: 'Consolas', monospace; letter-spacing: 2px;"
        )
        lay.addWidget(logo)
        lay.addWidget(sub)

        # ── Avatar preview ─────────────────────────────────────────
        avatar_row = QHBoxLayout()
        avatar_row.addStretch()
        self._avatar = AvatarCircle("?", 72)
        avatar_row.addWidget(self._avatar)
        avatar_row.addStretch()
        lay.addLayout(avatar_row)

        # ── Name input ─────────────────────────────────────────────
        name_lbl = QLabel("YOUR NAME")
        name_lbl.setAlignment(Qt.AlignCenter)
        name_lbl.setStyleSheet(
            f"color: {PAL['text_sec']}; font-size: 10px;"
            f" font-family: 'Consolas', monospace; letter-spacing: 3px;"
        )
        lay.addWidget(name_lbl)

        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText("Type your name or select below…")
        self._name_input.setAlignment(Qt.AlignCenter)
        self._name_input.setStyleSheet(f"""
            QLineEdit {{
                background: {PAL['mid']};
                border: 1px solid {PAL['border']};
                border-radius: 8px;
                padding: 10px 16px;
                font-size: 16px;
                font-family: 'Consolas', monospace;
                color: {PAL['accent']};
                letter-spacing: 2px;
            }}
            QLineEdit:focus {{
                border-color: {PAL['accent']};
            }}
        """)
        self._name_input.textChanged.connect(self._on_name_changed)
        lay.addWidget(self._name_input)

        # ── Existing profiles ──────────────────────────────────────
        existing = profile_store.list_profiles(PROFILES_DIR)
        if existing:
            prof_lbl = QLabel("SAVED PROFILES")
            prof_lbl.setStyleSheet(
                f"color: {PAL['text_sec']}; font-size: 10px;"
                f" font-family: 'Consolas', monospace; letter-spacing: 3px;"
            )
            lay.addWidget(prof_lbl)

            self._list = QListWidget()
            self._list.setMaximumHeight(100)
            self._list.setStyleSheet(f"""
                QListWidget {{
                    background: {PAL['mid']};
                    border: 1px solid {PAL['border']};
                    border-radius: 6px;
                }}
                QListWidget::item {{
                    padding: 8px 12px;
                    color: {PAL['text']};
                    font-family: 'Consolas', monospace;
                    font-size: 13px;
                    border-radius: 4px;
                }}
                QListWidget::item:selected {{
                    background: {PAL['accent_dk']};
                    color: {PAL['accent']};
                }}
            """)
            for name in existing:
                self._list.addItem(f"  {name}")
            self._list.itemClicked.connect(self._on_profile_clicked)
            lay.addWidget(self._list)

        # ── Enter button ───────────────────────────────────────────
        self._enter_btn = QPushButton("ENTER SYSTEM")
        self._enter_btn.setMinimumHeight(46)
        self._enter_btn.setStyleSheet(f"""
            QPushButton {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {PAL['accent_dk']}, stop:1 {PAL['accent']});
                color: #070F18;
                border: none;
                border-radius: 8px;
                font-size: 14px;
                font-weight: bold;
                font-family: 'Consolas', monospace;
                letter-spacing: 3px;
                padding: 10px;
            }}
            QPushButton:hover {{
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 {PAL['accent']}, stop:1 {PAL['accent2']});
            }}
        """)
        self._enter_btn.clicked.connect(self._confirm)
        lay.addWidget(self._enter_btn)

        # Guest option
        guest_btn = QPushButton("Continue as Guest")
        guest_btn.setStyleSheet(
            f"background: transparent; color: {PAL['text_sec']};"
            f" border: none; font-size: 11px; font-family: 'Consolas';"
        )
        guest_btn.clicked.connect(lambda: (UserSession.set("Guest"), self.accept()))
        lay.addWidget(guest_btn, alignment=Qt.AlignCenter)

    def _on_name_changed(self, text: str):
        first = text.strip()[0].upper() if text.strip() else "?"
        self._avatar.set_letter(first)

    def _on_profile_clicked(self, item: QListWidgetItem):
        name = item.text().strip()
        self._name_input.setText(name)
        self._avatar.set_letter(name[0] if name else "?")

    def _confirm(self):
        name = self._name_input.text().strip() or "Guest"
        UserSession.set(name)
        self.accept()
