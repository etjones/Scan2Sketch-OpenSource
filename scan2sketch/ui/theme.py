"""Central, switchable Scan2Sketch appearance built on Qt palettes."""

from __future__ import annotations

from dataclasses import dataclass
from ..i18n import tr

try:
    from PySide import QtGui, QtWidgets
except ImportError:
    try:
        from PySide6 import QtGui, QtWidgets
    except ImportError:
        QtGui = QtWidgets = None


def theme_labels():
    return (
        (tr("theme.freecad"), "freecad"),
        (tr("theme.dark"), "dark"),
        (tr("theme.light"), "light"),
    )


THEME_LABELS = theme_labels()
_current_mode = "freecad"


@dataclass(frozen=True)
class ThemeColors:
    window: str
    card: str
    raised: str
    text: str
    muted: str
    border: str
    input: str
    accent: str
    accent_hover: str
    accent_text: str
    canvas: str


def current_theme_mode() -> str:
    return _current_mode


def _hex(color) -> str:
    return color.name(QtGui.QColor.HexRgb)


def theme_colors(mode: str) -> ThemeColors:
    if mode == "dark":
        return ThemeColors(
            "#1f2125", "#272a2f", "#30343a", "#f2f3f5", "#aeb4be",
            "#464b54", "#181a1d", "#4f8cff", "#6ba0ff", "#ffffff", "#17191c",
        )
    if mode == "light":
        return ThemeColors(
            "#f4f6f8", "#ffffff", "#eef1f5", "#20242a", "#68707d",
            "#cfd5dd", "#ffffff", "#2563d9", "#174fb9", "#ffffff", "#e8ebef",
        )
    palette = QtWidgets.QApplication.palette()
    placeholder_role = getattr(QtGui.QPalette, "PlaceholderText", QtGui.QPalette.Mid)
    return ThemeColors(
        _hex(palette.color(QtGui.QPalette.Window)),
        _hex(palette.color(QtGui.QPalette.Base)),
        _hex(palette.color(QtGui.QPalette.AlternateBase)),
        _hex(palette.color(QtGui.QPalette.WindowText)),
        _hex(palette.color(placeholder_role)),
        _hex(palette.color(QtGui.QPalette.Mid)),
        _hex(palette.color(QtGui.QPalette.Base)),
        _hex(palette.color(QtGui.QPalette.Highlight)),
        _hex(palette.color(QtGui.QPalette.Link)),
        _hex(palette.color(QtGui.QPalette.HighlightedText)),
        _hex(palette.color(QtGui.QPalette.Dark)),
    )


def _palette(colors: ThemeColors):
    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.Window, QtGui.QColor(colors.window))
    palette.setColor(QtGui.QPalette.WindowText, QtGui.QColor(colors.text))
    palette.setColor(QtGui.QPalette.Base, QtGui.QColor(colors.input))
    palette.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(colors.raised))
    palette.setColor(QtGui.QPalette.Text, QtGui.QColor(colors.text))
    palette.setColor(QtGui.QPalette.Button, QtGui.QColor(colors.raised))
    palette.setColor(QtGui.QPalette.ButtonText, QtGui.QColor(colors.text))
    palette.setColor(QtGui.QPalette.Highlight, QtGui.QColor(colors.accent))
    palette.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor(colors.accent_text))
    palette.setColor(QtGui.QPalette.ToolTipBase, QtGui.QColor(colors.card))
    palette.setColor(QtGui.QPalette.ToolTipText, QtGui.QColor(colors.text))
    return palette


def apply_theme(widget, mode: str):
    """Apply a scoped theme without altering the surrounding FreeCAD application."""
    global _current_mode
    if mode not in {value for _label, value in theme_labels()}:
        mode = "freecad"
    _current_mode = mode
    colors = theme_colors(mode)
    widget.setProperty("scan2sketchWindow", True)
    widget.setPalette(_palette(colors))
    widget.setStyleSheet(
        f"""
        QWidget[scan2sketchWindow="true"] {{
            background: {colors.window}; color: {colors.text};
        }}
        QGroupBox {{
            background: {colors.card}; border: 1px solid {colors.border};
            border-radius: 9px; margin-top: 14px; padding: 16px 12px 12px 12px;
            font-weight: 500;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin; left: 12px; padding: 0 5px;
            color: {colors.text};
        }}
        QWidget#scan2sketchSidebar, QWidget#scan2sketchPage {{
            background: {colors.window}; color: {colors.text};
        }}
        QLabel, QCheckBox, QRadioButton {{
            color: {colors.text}; background: transparent;
        }}
        QTabWidget::pane {{
            background: {colors.window}; border: 1px solid {colors.border};
            border-radius: 6px;
        }}
        QTabBar::tab {{
            background: {colors.raised}; color: {colors.text};
            border: 1px solid {colors.border}; padding: 8px 12px;
        }}
        QTabBar::tab:selected {{
            background: {colors.card}; color: {colors.accent};
            border-bottom-color: {colors.card};
        }}
        QToolBox {{
            background: {colors.window}; color: {colors.text};
            border: 0;
        }}
        QToolBox::tab {{
            background: {colors.raised}; color: {colors.text};
            border: 1px solid {colors.border}; border-radius: 5px;
            padding: 9px 10px; font-weight: 600;
        }}
        QToolBox::tab:selected {{
            background: {colors.card}; color: {colors.accent};
            border-color: {colors.accent};
        }}
        QSplitter::handle {{ background: {colors.border}; }}
        QScrollBar:vertical, QScrollBar:horizontal {{
            background: {colors.window}; border: 0; margin: 0;
        }}
        QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
            background: {colors.border}; border-radius: 4px; min-height: 24px;
            min-width: 24px;
        }}
        QScrollBar::add-line, QScrollBar::sub-line {{
            width: 0; height: 0;
        }}
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
            min-height: 30px; padding: 2px 8px; background: {colors.input};
            color: {colors.text}; border: 1px solid {colors.border}; border-radius: 6px;
            selection-background-color: {colors.accent};
        }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
            border: 1px solid {colors.accent};
        }}
        QPushButton {{
            min-height: 30px; padding: 2px 12px; background: {colors.raised};
            color: {colors.text}; border: 1px solid {colors.border}; border-radius: 6px;
        }}
        QPushButton:hover {{ border-color: {colors.accent}; }}
        QPushButton:pressed, QPushButton:checked {{ background: {colors.card}; }}
        QPushButton#primaryButton {{
            background: {colors.accent}; color: {colors.accent_text};
            border-color: {colors.accent};
        }}
        QPushButton#primaryButton:hover {{ background: {colors.accent_hover}; }}
        QFrame#workflowSteps {{
            background: {colors.card}; border: 1px solid {colors.accent};
            border-radius: 10px;
        }}
        QToolButton#workflowStep {{
            min-height: 42px; padding: 5px 10px;
            border: 1px solid transparent; border-radius: 8px;
            background: transparent; text-align: left;
        }}
        QToolButton#workflowStep:hover {{
            background: {colors.raised}; border-color: {colors.accent};
        }}
        QToolButton#workflowStep[active="true"] {{
            background: {colors.raised}; border-color: {colors.accent};
            font-weight: 600;
        }}
        QToolButton#workflowStep:disabled {{ color: {colors.muted}; }}
        QFrame#calibrationLock {{
            background: {colors.raised}; border: 2px solid {colors.accent};
            border-radius: 10px;
        }}
        QLabel#workflowArrow {{
            color: {colors.accent}; font-size: 24px; font-weight: 700;
        }}
        QLabel#qualityHeadline {{
            color: {colors.accent}; font-size: 16px; font-weight: 650;
            padding-bottom: 3px;
        }}
        QLabel#reviewProgress {{
            color: {colors.muted}; font-size: 12px; padding-bottom: 4px;
        }}
        QLabel#assistantStep {{
            color: {colors.accent}; font-size: 15px; font-weight: 650;
            padding-right: 8px;
        }}
        QLabel#assistantQuestion {{
            color: {colors.text}; font-size: 13px;
        }}
        QProgressBar#assistantProgress {{
            min-height: 22px; color: {colors.text}; text-align: center;
            background: {colors.input}; border: 1px solid {colors.border};
            border-radius: 6px;
        }}
        QProgressBar#assistantProgress::chunk {{
            background: {colors.accent}; border-radius: 5px;
        }}
        QPushButton:disabled {{ color: {colors.muted}; border-color: {colors.border}; }}
        QListWidget {{
            background: {colors.card}; color: {colors.text};
            border: 1px solid {colors.border}; border-radius: 7px; padding: 4px;
        }}
        QListWidget::item {{ padding: 7px; border-radius: 4px; }}
        QListWidget::item:selected {{
            background: {colors.accent}; color: {colors.accent_text};
        }}
        QSplitter::handle {{ background: {colors.border}; width: 1px; }}
        QCheckBox {{ spacing: 7px; }}
        QTabWidget::pane {{
            border: 1px solid {colors.border}; border-radius: 8px;
            background: {colors.card}; top: -1px;
        }}
        QTabBar::tab {{
            background: {colors.raised}; color: {colors.muted};
            padding: 8px 10px; border: 1px solid {colors.border};
            border-bottom: none;
        }}
        QTabBar::tab:selected {{
            background: {colors.card}; color: {colors.accent};
            font-weight: 650;
        }}
        QToolTip {{
            background: {colors.card}; color: {colors.text};
            border: 1px solid {colors.border}; padding: 5px;
        }}
        """
    )
    return colors
