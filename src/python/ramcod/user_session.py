"""
ramcod/user_session.py
───────────────────────
Global user session — name + avatar letter, shared across all panels.
Author : Alonso Martin Diez - Biomedical Engineering - UEM 2026
"""
from __future__ import annotations

class UserSession:
    """Singleton-style session holder. Import and use anywhere."""
    name:   str = "Guest"
    avatar: str = "G"      # First letter of name, used for avatar circle

    @classmethod
    def set(cls, name: str):
        cls.name   = name.strip() or "Guest"
        cls.avatar = cls.name[0].upper()

    @classmethod
    def display_name(cls) -> str:
        return cls.name
