"""Builds the two QSS themes from :mod:`mihomo_lite.ui.tokens`.

QSS has no variables, so the checked-in stylesheet files are generated from the
same palette the custom-painted components use.  Run
``python tools/build_stylesheets.py`` after changing a token; tests verify that
the committed files are up to date.
"""

from __future__ import annotations

from mihomo_lite.ui import tokens

_FONT_STACK = '"Inter", "Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", sans-serif'
_MONO_STACK = '"JetBrains Mono", "Cascadia Code", "Consolas", monospace'


def _rgba(hex_value: str, alpha: float) -> str:
    value = hex_value.lstrip("#")
    r, g, b = int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha:.3f})"


def build(theme: str) -> str:
    dark = theme != "light"
    p = tokens.palette(theme)
    c = p.__getitem__

    def a(token: str, alpha: int) -> str:
        return _rgba(c(token), alpha / 255.0)

    def w(alpha: int) -> str:
        return f"rgba(255, 255, 255, {alpha / 255.0:.3f})"

    def k(alpha: int) -> str:
        return f"rgba(0, 0, 0, {alpha / 255.0:.3f})"

    # Theme-dependent material constants ---------------------------------
    if dark:
        primary_gradient = "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4d88f2, stop:1 #366ed7)"
        primary_hover = "#5b95ff"
        primary_pressed = "#2f63c8"
        primary_text = "#ffffff"
        primary_disabled_bg = "rgba(77, 136, 242, 0.22)"
        primary_disabled_text = "rgba(242, 246, 253, 0.42)"
        primary_focus = "#cfe4ff"
        button_bg = "rgba(255, 255, 255, 0.065)"
        button_border = "rgba(255, 255, 255, 0.10)"
        button_hover_bg = "rgba(255, 255, 255, 0.115)"
        button_hover_border = "rgba(255, 255, 255, 0.20)"
        button_pressed_bg = "rgba(255, 255, 255, 0.16)"
        button_pressed_border = "rgba(255, 255, 255, 0.28)"
        input_border = "rgba(255, 255, 255, 0.10)"
        input_focus_bg = "#101b2c"
        card_bg = "rgba(255, 255, 255, 0.050)"
        card_border = "rgba(255, 255, 255, 0.085)"
        card_radius = "18px"
        list_bg = "rgba(5, 9, 16, 0.24)"
        list_border = "rgba(255, 255, 255, 0.07)"
        list_selected_bg = "rgba(110, 168, 255, 0.20)"
        scroll_handle = "rgba(255, 255, 255, 0.16)"
        scroll_handle_hover = "rgba(255, 255, 255, 0.28)"
        menu_bg = "#141d2c"
        tooltip_bg = "#1a2537"
        popup_bg = "#172235"
        hero_button_connected_bg = "rgba(255, 255, 255, 0.07)"
        hero_button_connected_hover = "rgba(255, 255, 255, 0.13)"
        hero_button_connected_border = "rgba(255, 255, 255, 0.22)"
        hero_button_connected_text = c("text")
        floating_bg = "rgba(255, 255, 255, 0.045)"
        floating_border = "rgba(255, 255, 255, 0.085)"
        floating_checked = c("text")
        floating_hover = c("text_dim")
        segmented_bg = "rgba(5, 9, 16, 0.30)"
        table_bg = "rgba(5, 9, 16, 0.20)"
        checkbox_bg = "rgba(5, 9, 16, 0.42)"
        checkbox_border = "rgba(255, 255, 255, 0.22)"
        chip_bg = "rgba(255, 255, 255, 0.065)"
        chip_checked_bg = c("accent")
        chip_checked_text = "#06101f"
        profile_card_bg = "rgba(255, 255, 255, 0.045)"
        profile_card_hover = "rgba(255, 255, 255, 0.075)"
        profile_card_selected = "rgba(110, 168, 255, 0.16)"
        profile_card_selected_border = "rgba(110, 168, 255, 0.50)"
        footer_bg = "transparent"
        win_hover_bg = "rgba(255, 255, 255, 0.11)"
        win_hover_border = "rgba(255, 255, 255, 0.14)"
        win_pressed_bg = "rgba(255, 255, 255, 0.22)"
        win_pressed_border = "rgba(255, 255, 255, 0.26)"
    else:
        primary_gradient = "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #3574e6, stop:1 #2563d9)"
        primary_hover = "#3f7ff0"
        primary_pressed = "#1f56c4"
        primary_text = "#ffffff"
        primary_disabled_bg = "rgba(47, 111, 235, 0.16)"
        primary_disabled_text = "rgba(49, 60, 78, 0.46)"
        primary_focus = "#1f4fc0"
        button_bg = "#ffffff"
        button_border = "rgba(21, 36, 60, 0.10)"
        button_hover_bg = "#ffffff"
        button_hover_border = "rgba(47, 111, 235, 0.36)"
        button_pressed_bg = "rgba(21, 36, 60, 0.11)"
        button_pressed_border = "rgba(21, 36, 60, 0.22)"
        input_border = "rgba(21, 36, 60, 0.12)"
        input_focus_bg = "#ffffff"
        card_bg = "rgba(255, 255, 255, 0.58)"
        card_border = "rgba(255, 255, 255, 0.86)"
        card_radius = "18px"
        list_bg = "rgba(255, 255, 255, 0.62)"
        list_border = "rgba(21, 36, 60, 0.07)"
        list_selected_bg = "rgba(47, 111, 235, 0.11)"
        scroll_handle = "rgba(36, 55, 86, 0.22)"
        scroll_handle_hover = "rgba(36, 55, 86, 0.36)"
        menu_bg = "#ffffff"
        tooltip_bg = "#16243a"
        popup_bg = "#ffffff"
        hero_button_connected_bg = "rgba(255, 255, 255, 0.86)"
        hero_button_connected_hover = "#ffffff"
        hero_button_connected_border = "rgba(21, 36, 60, 0.14)"
        hero_button_connected_text = c("text")
        floating_bg = "rgba(255, 255, 255, 0.58)"
        floating_border = "rgba(255, 255, 255, 0.86)"
        floating_checked = "#1c4fc4"
        floating_hover = c("text_mute")
        segmented_bg = "rgba(21, 36, 60, 0.06)"
        table_bg = "rgba(255, 255, 255, 0.60)"
        checkbox_bg = "#ffffff"
        checkbox_border = "rgba(21, 36, 60, 0.22)"
        chip_bg = "rgba(255, 255, 255, 0.72)"
        chip_checked_bg = c("accent")
        chip_checked_text = "#ffffff"
        profile_card_bg = "rgba(255, 255, 255, 0.62)"
        profile_card_hover = "#ffffff"
        profile_card_selected = "rgba(47, 111, 235, 0.09)"
        profile_card_selected_border = "rgba(47, 111, 235, 0.42)"
        footer_bg = "transparent"
        # Caption buttons sit on the pale title bar in light mode, so feedback
        # needs a tinted ink wash rather than translucent white to be visible.
        win_hover_bg = "rgba(21, 36, 60, 0.075)"
        win_hover_border = "rgba(21, 36, 60, 0.10)"
        win_pressed_bg = "rgba(21, 36, 60, 0.16)"
        win_pressed_border = "rgba(21, 36, 60, 0.20)"

    status = {
        "stopped": (a("neutral", 30), a("neutral", 62), c("text_dim")),
        "connected": (a("ok", 32), a("ok", 72), c("ok")),
        "starting": (a("warn", 30), a("warn", 70), c("warn")),
        "stopping": (a("warn", 30), a("warn", 70), c("warn")),
        "error": (a("error", 30), a("error", 70), c("error")),
    }

    parts: list[str] = []
    add = parts.append

    add(f"/* Mihomo Lite — depth glass ({theme}). Generated from ui/tokens.py; do not hand-edit. */\n")

    # ---- base ----------------------------------------------------------
    add(f"""
QWidget {{
    background: transparent;
    color: {c('text')};
    font-family: {_FONT_STACK};
    font-size: 14px;
}}
QMainWindow, QDialog, QMessageBox, QInputDialog {{
    background-color: {c('bg')};
}}
QDialog QWidget, QMessageBox QWidget {{ background: transparent; }}
QMessageBox QLabel {{ color: {c('text')}; }}
QScrollArea {{ border: none; background: transparent; }}
QSplitter::handle {{ background: transparent; }}
""")

    # ---- window chrome -------------------------------------------------
    add(f"""
/* ---- window chrome -------------------------------------------------- */
QWidget#TitleBar {{ background: transparent; }}
QLabel#TitleDot {{ color: {a('accent', 230)}; font-size: 9px; padding-right: 1px; }}
QLabel#TitleText {{
    color: {a('text', 150)};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.8px;
}}
QFrame#TitleDivider {{ background: {a('text', 38)}; border: none; border-radius: 0; }}
QLabel#TitleStatusDot {{ background: {c('neutral')}; border-radius: 3px; }}
QLabel#TitleStatusDot[state="connected"] {{ background: {c('ok')}; }}
QLabel#TitleStatusDot[state="starting"], QLabel#TitleStatusDot[state="stopping"] {{ background: {c('warn')}; }}
QLabel#TitleStatusDot[state="error"] {{ background: {c('error')}; }}
QLabel#TitleStatus {{ color: {c('text_mute')}; font-size: 11px; font-weight: 500; padding-left: 2px; }}
QLabel#TitleStatus[state="connected"] {{ color: {c('ok')}; }}
QLabel#TitleStatus[state="starting"], QLabel#TitleStatus[state="stopping"] {{ color: {c('warn')}; }}
QLabel#TitleStatus[state="error"] {{ color: {c('error')}; }}

QPushButton#WinButton, QPushButton#WinClose {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    color: {a('text', 135)};
    font-size: 12px;
    font-weight: 500;
    padding: 0;
    min-height: 0;
}}
QPushButton#WinButton:hover {{
    background: {win_hover_bg};
    border-color: {win_hover_border};
    color: {c('text')};
}}
QPushButton#WinButton:pressed {{
    background: {win_pressed_bg};
    border-color: {win_pressed_border};
    color: {c('text')};
}}
QPushButton#WinClose:hover {{
    background: {a('error', 220)};
    border-color: {a('error', 150)};
    color: #ffffff;
}}
QPushButton#WinClose:pressed {{
    background: {a('error', 255)};
    border-color: {a('error', 190)};
    color: #ffffff;
}}
""")

    # ---- sidebar & brand ----------------------------------------------
    add(f"""
/* ---- sidebar & brand ------------------------------------------------ */
QFrame#Sidebar, QFrame#SidebarSummary {{ background: transparent; border: none; }}
QFrame#SidebarLine {{ background: {a('text', 26)}; border: none; border-radius: 0; }}
QLabel#Brand {{ font-size: 17px; font-weight: 700; letter-spacing: -0.2px; color: {c('text')}; padding: 0; }}
QLabel#BrandSub {{ color: {c('text_mute')}; font-size: 11px; padding: 0; }}
QLabel#SidebarState {{ font-size: 13px; font-weight: 600; color: {c('text')}; }}
QLabel#SidebarNode {{ font-size: 12px; color: {c('text_dim')}; }}
QLabel#SidebarMeta {{ font-size: 11px; color: {c('text_mute')}; }}
QLabel#SidebarStatusDot {{ background: {c('neutral')}; border-radius: 4px; }}
QLabel#SidebarStatusDot[state="connected"] {{ background: {c('ok')}; }}
QLabel#SidebarStatusDot[state="starting"], QLabel#SidebarStatusDot[state="stopping"] {{ background: {c('warn')}; }}
QLabel#SidebarStatusDot[state="error"] {{ background: {c('error')}; }}
QListWidget#Nav {{
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
    outline: 0;
}}
QListWidget#Nav:focus {{ border: none; }}
QListWidget#Nav::item {{ background: transparent; border: none; padding: 0; margin: 0; }}
""")

    # ---- page typography ----------------------------------------------
    add(f"""
/* ---- typography ----------------------------------------------------- */
QLabel#PageTitle {{
    font-size: 25px;
    font-weight: 700;
    letter-spacing: -0.3px;
    color: {c('text')};
}}
QLabel#PageSubtitle {{ font-size: 13px; color: {c('text_mute')}; }}
QLabel#MetricLabel {{
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.5px;
    color: {c('text_mute')};
}}
QLabel#Metric {{
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.3px;
    color: {c('text')};
}}
QLabel#PanelTitle {{ font-size: 14px; font-weight: 600; color: {c('text')}; }}
QLabel#ModeTitle {{ font-size: 15px; font-weight: 600; color: {c('text')}; }}
QLabel#SectionTitle {{ font-size: 16px; font-weight: 600; letter-spacing: -0.1px; color: {c('text')}; }}
QLabel#RowTitle {{ font-size: 13px; font-weight: 500; color: {c('text')}; }}
QLabel#FieldLabel {{ font-size: 13px; color: {c('text_dim')}; }}
QLabel#AboutName {{ font-size: 17px; font-weight: 700; color: {c('text')}; }}
QFrame#RowDivider {{ background: {a('text', 22)}; border: none; border-radius: 0; }}
QFrame#SettingsFooter {{ background: transparent; border: none; }}
QFrame#SettingsCard {{ background: transparent; border: none; }}
QLabel#EmptyTitle {{ font-size: 15px; font-weight: 600; color: {c('text')}; }}
QLabel#PanelHint {{ font-size: 12px; color: {c('text_mute')}; }}
QLabel#Hint {{ color: {c('text_mute')}; font-size: 12px; }}
QLabel#KeyValue {{ font-size: 13px; font-weight: 500; color: {c('text')}; }}
QLabel#HeroHeadline {{ font-size: 23px; font-weight: 700; letter-spacing: -0.3px; color: {c('text')}; }}
QLabel#HeroSub {{ font-size: 12px; color: {c('text_dim')}; line-height: 1.35; }}
QLabel#HeroChip {{
    background: {a('accent', 28)};
    border: 1px solid {a('accent', 68)};
    border-radius: 10px;
    padding: 3px 10px;
    color: {c('ice')};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.8px;
}}
QLabel#FooterText {{ color: {c('text_mute') if dark else '#636366'}; font-size: 11px; }}
QLabel#LegendText {{ font-size: 11px; color: {c('text_dim')}; padding-right: 4px; }}
QLabel#LegendDotDown {{ background: {c('accent')}; border-radius: 3px; }}
QLabel#LegendDotUp {{ background: {c('lilac')}; border-radius: 3px; }}
QLabel#SpeedValue {{ font-size: 35px; font-weight: 700; letter-spacing: -1.0px; color: {c('text')}; }}
QLabel#SpeedUnit {{ font-size: 12px; font-weight: 600; color: {c('text_mute')}; padding-bottom: 5px; }}
QLabel#SpeedCaption {{ font-size: 11px; color: {c('text_mute')}; }}
QLabel#StatValue {{ font-size: 17px; font-weight: 600; letter-spacing: -0.2px; color: {c('text')}; }}
QLabel#StatValueBlue {{ font-size: 17px; font-weight: 600; letter-spacing: -0.2px; color: {c('accent') if dark else '#2b63d9'}; }}
QLabel#StatValueLilac {{ font-size: 17px; font-weight: 600; letter-spacing: -0.2px; color: {c('lilac') if dark else '#6652d9'}; }}
QLabel#StatSub {{ font-size: 12px; color: {c('text_mute')}; }}
QLabel#MiniCaption {{ font-size: 9px; font-weight: 600; letter-spacing: 1.2px; color: {c('text_mute')}; }}
QLabel#MiniValue {{ font-size: 14px; font-weight: 600; color: {c('text')}; }}
QFrame#StatDivider {{ background: {a('text', 26)}; border: none; border-radius: 0; }}
""")

    # ---- glass surfaces & legacy cards --------------------------------
    add(f"""
/* ---- surfaces ------------------------------------------------------- */
QFrame#GlassPanel, QFrame#HeroPanel, QFrame#ChartPanel, QFrame#StatsStrip {{
    background: transparent;
    border: none;
}}
QFrame#Card, QFrame#HeroCard {{
    background: {card_bg};
    border: 1px solid {card_border};
    border-radius: {card_radius};
}}
QFrame#StatTile {{
    background: {a('text', 12 if dark else 14)};
    border: 1px solid {a('text', 16 if dark else 18)};
    border-radius: 11px;
}}
""")

    # ---- buttons -------------------------------------------------------
    add(f"""
/* ---- buttons -------------------------------------------------------- */
QPushButton {{
    background: {button_bg};
    border: 1px solid {button_border};
    border-radius: 12px;
    padding: 9px 16px;
    min-height: 20px;
    color: {c('text')};
    font-weight: 500;
}}
QPushButton:hover {{ background: {button_hover_bg}; border-color: {button_hover_border}; }}
QPushButton:pressed {{ background: {button_pressed_bg}; border-color: {button_pressed_border}; }}
QPushButton:disabled {{
    color: {a('text', 80)};
    background: {a('text', 10)};
    border-color: {a('text', 10)};
}}
QPushButton:focus {{ border-color: {c('accent')}; }}

QPushButton#Primary {{
    background: {primary_gradient};
    border: 1px solid {w(34)};
    border-radius: 13px;
    color: {primary_text};
    font-weight: 600;
    padding: 10px 22px;
}}
QPushButton#Primary:hover {{ background: {primary_hover}; border-color: {w(48)}; }}
QPushButton#Primary:pressed {{ background: {primary_pressed}; }}
QPushButton#Primary:focus {{ border: 1px solid {primary_focus}; }}
QPushButton#Primary:disabled {{
    background: {primary_disabled_bg};
    border-color: transparent;
    color: {primary_disabled_text};
}}

QPushButton#Secondary {{
    background: {button_bg};
    border: 1px solid {button_border};
    border-radius: 12px;
    color: {c('text')};
    font-weight: 500;
}}
QPushButton#Secondary:hover {{ background: {button_hover_bg}; border-color: {button_hover_border}; }}
QPushButton#Secondary:pressed {{ background: {button_pressed_bg}; border-color: {button_pressed_border}; }}
QPushButton#Secondary:focus {{ border-color: {c('accent')}; }}

QPushButton#HeroButton {{
    background: {primary_gradient};
    border: 1px solid {w(38)};
    border-radius: 15px;
    color: {primary_text};
    font-size: 14px;
    font-weight: 600;
    padding: 0 40px;
    min-height: 46px;
    min-width: 204px;
}}
QPushButton#HeroButton:hover {{ background: {primary_hover}; border-color: {w(54)}; }}
QPushButton#HeroButton:pressed {{ background: {primary_pressed}; }}
QPushButton#HeroButton:focus {{ border: 1px solid {primary_focus}; }}
QPushButton#HeroButton:disabled {{
    background: {primary_disabled_bg};
    border-color: transparent;
    color: {primary_disabled_text};
}}
QPushButton#HeroButton[connected="true"] {{
    background: {hero_button_connected_bg};
    border: 1px solid {hero_button_connected_border};
    color: {hero_button_connected_text};
}}
QPushButton#HeroButton[connected="true"]:hover {{
    background: {hero_button_connected_hover};
    border-color: {a('accent', 120)};
}}
QPushButton#HeroButton[connected="true"]:pressed {{ background: {w(18)}; }}
QPushButton#HeroButton[connected="true"]:focus {{ border-color: {c('accent')}; }}

QPushButton#Chip {{
    background: {chip_bg};
    border: 1px solid {button_border};
    border-radius: 11px;
    padding: 6px 14px;
    min-height: 18px;
    color: {c('text_dim')};
    font-weight: 500;
}}
QPushButton#Chip:hover {{ color: {c('text')}; border-color: {a('accent', 130)}; background: {button_hover_bg}; }}
QPushButton#Chip:pressed {{ color: {c('text')}; background: {button_pressed_bg}; border-color: {a('accent', 170)}; }}
QPushButton#Chip:checked {{
    background: {chip_checked_bg};
    border: 1px solid {w(40)};
    color: {chip_checked_text};
    font-weight: 600;
}}
QPushButton#Chip:checked:pressed {{ background: {primary_pressed}; }}
QPushButton#Chip:focus {{ border: 1px solid {c('accent')}; }}

QPushButton#Danger {{
    color: {c('error')};
    border: 1px solid {a('error', 80)};
    background: {a('error', 18)};
}}
QPushButton#Danger:hover {{ background: {a('error', 34)}; border-color: {a('error', 130)}; }}
QPushButton#Danger:pressed {{ background: {a('error', 56)}; border-color: {a('error', 170)}; }}
QPushButton#Danger:focus {{ border-color: {c('error')}; }}

QPushButton#Ghost {{
    background: transparent;
    border: 1px solid transparent;
    color: {c('text_dim')};
}}
QPushButton#Ghost:hover {{ background: {w(18)}; color: {c('text')}; }}
QPushButton#Ghost:pressed {{ background: {w(30)}; color: {c('text')}; }}
QPushButton#Ghost:focus {{ border: 1px solid {c('accent')}; }}

QPushButton#QuietButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 12px;
    color: {c('text_dim')};
    padding: 6px 12px;
    min-height: 18px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#QuietButton:hover {{ background: {button_bg}; color: {c('text')}; border-color: {button_border}; }}
QPushButton#QuietButton:pressed {{ background: {button_pressed_bg}; color: {c('text')}; border-color: {button_pressed_border}; }}
QPushButton#QuietButton:focus {{ border-color: {c('accent')}; }}
QPushButton#QuietButton:disabled {{ color: {a('text', 118)}; background: transparent; border-color: transparent; }}

QPushButton#LinkButton {{
    background: transparent;
    border: none;
    padding: 2px 0;
    min-height: 0;
    color: {c('accent')};
    font-weight: 500;
}}
QPushButton#LinkButton:hover {{ color: {c('accent_hover')}; }}
QPushButton#LinkButton:pressed {{ color: {c('accent_pressed')}; }}

QPushButton#IconButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 6px;
    min-height: 0;
    color: {c('text_dim')};
}}
QPushButton#IconButton:hover {{ background: {button_bg}; border-color: {button_border}; color: {c('text')}; }}
QPushButton#IconButton:pressed {{ background: {button_pressed_bg}; border-color: {button_pressed_border}; color: {c('text')}; }}

QPushButton#Chip:disabled, QPushButton#Secondary:disabled, QPushButton#Danger:disabled {{
    color: {a('text', 76)};
    background: {a('text', 10)};
    border-color: {a('text', 10)};
}}
""")

    # ---- floating nav ---------------------------------------------------
    add(f"""
/* ---- floating segmented navigation --------------------------------- */
QFrame#FloatingNav {{
    background: {floating_bg};
    border: 1px solid {floating_border};
    border-radius: 21px;
}}
QPushButton#FloatingNavButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 17px;
    padding: 4px 14px;
    min-height: 24px;
    color: {c('text_dim')};
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#FloatingNavButton:hover {{ background: transparent; border-color: transparent; color: {floating_hover}; }}
QPushButton#FloatingNavButton:pressed {{ color: {floating_checked}; }}
QPushButton#FloatingNavButton:checked {{ background: transparent; border-color: transparent; color: {floating_checked}; font-weight: 600; }}
QPushButton#FloatingNavButton:checked:pressed {{ color: {floating_checked}; }}
QPushButton#FloatingNavButton:checked:hover {{ background: transparent; border-color: transparent; color: {floating_checked}; }}
QPushButton#FloatingNavButton:focus {{ border: 1px solid {c('accent')}; }}
QPushButton#FloatingNavButton:disabled {{ background: transparent; border-color: transparent; color: {a('text', 70)}; }}
""")

    # ---- inputs ---------------------------------------------------------
    add(f"""
/* ---- inputs --------------------------------------------------------- */
QLineEdit, QSpinBox, QComboBox, QDoubleSpinBox, QPlainTextEdit {{
    background: {c('input')};
    border: 1px solid {input_border};
    border-radius: 11px;
    padding: 8px 12px;
    min-height: 20px;
    color: {c('text')};
    selection-background-color: {a('accent', 105)};
    selection-color: {c('text')};
}}
QLineEdit:hover, QSpinBox:hover, QComboBox:hover, QDoubleSpinBox:hover {{ border-color: {a('accent', 85)}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
    border-color: {c('accent')};
    background: {input_focus_bg};
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled, QDoubleSpinBox:disabled {{
    color: {a('text', 80)};
    background: {a('text', 10)};
    border-color: {a('text', 14)};
}}
QComboBox {{ padding-right: 34px; }}
QComboBox::drop-down {{ border: none; width: 30px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url(__ICON_DIR__/chevron-down.svg); width: 11px; height: 11px; }}
QComboBox::down-arrow:disabled {{ image: url(__ICON_DIR__/chevron-down.svg); }}
QComboBox QAbstractItemView {{
    background: {popup_bg};
    border: 1px solid {input_border};
    border-radius: 12px;
    padding: 5px;
    outline: none;
    color: {c('text')};
    selection-background-color: {a('accent', 72)};
    selection-color: {c('text')};
}}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 4px 10px; border-radius: 7px; }}
QSpinBox {{ padding-right: 34px; }}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 28px;
    background: {w(14)};
    border-left: 1px solid {input_border};
}}
QSpinBox::up-button {{ border-top-right-radius: 10px; }}
QSpinBox::down-button {{ border-bottom-right-radius: 10px; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: {w(34)}; }}
QSpinBox::up-arrow {{ image: url(__ICON_DIR__/chevron-up.svg); width: 9px; height: 9px; }}
QSpinBox::down-arrow {{ image: url(__ICON_DIR__/chevron-down.svg); width: 9px; height: 9px; }}
QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled {{ image: none; }}

QCheckBox {{ spacing: 10px; min-height: 24px; color: {c('text_dim')}; }}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid {checkbox_border};
    background: {checkbox_bg};
}}
QCheckBox::indicator:hover {{ border-color: {c('accent')}; }}
QCheckBox::indicator:checked {{ background: {c('accent')}; border-color: {c('accent')}; image: url(__ICON_DIR__/check.svg); }}
QCheckBox:disabled {{ color: {a('text', 80)}; }}
QCheckBox::indicator:disabled {{ background: {a('text', 10)}; border-color: {a('text', 18)}; }}

QCheckBox#FilterChip {{
    background: {chip_bg};
    border: 1px solid {button_border};
    border-radius: 13px;
    padding: 4px 11px 4px 8px;
    min-height: 22px;
    color: {c('text_dim')};
    font-size: 12px;
    font-weight: 500;
}}
QCheckBox#FilterChip:hover {{ color: {c('text')}; border-color: {a('accent', 110)}; }}
QCheckBox#FilterChip:checked {{ color: {c('text')}; border-color: {a('accent', 120)}; background: {a('accent', 26 if dark else 22)}; }}
QCheckBox#FilterChip::indicator {{ width: 14px; height: 14px; border-radius: 5px; }}
QCheckBox#FilterChip::indicator:checked {{ background: {c('accent')}; border-color: {c('accent')}; image: url(__ICON_DIR__/check.svg); }}
QCheckBox#FilterChip:focus {{ border-color: {c('accent')}; }}

QProgressBar {{
    background: {k(90) if dark else a('text', 18)};
    border: 1px solid {a('text', 22)};
    border-radius: 5px;
    height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{ background: {c('accent')}; border-radius: 4px; }}
""")

    # ---- lists, tables, trees ------------------------------------------
    add(f"""
/* ---- lists, tables, trees ------------------------------------------ */
QListWidget {{
    background: {list_bg};
    border: 1px solid {list_border};
    border-radius: 16px;
    padding: 6px;
    outline: none;
    color: {c('text')};
}}
QListWidget:focus {{ border-color: {a('accent', 150)}; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 10px; margin: 1px 0; color: {c('text_dim')}; }}
QListWidget::item:hover {{ background: {a('text', 14 if dark else 12)}; color: {c('text')}; }}
QListWidget::item:selected {{ background: {list_selected_bg}; color: {c('text')}; }}

QTreeWidget, QTableWidget {{
    background: {table_bg};
    border: 1px solid {list_border};
    border-radius: 16px;
    padding: 6px;
    outline: none;
    alternate-background-color: {a('text', 8)};
    color: {c('text')};
}}
QTreeWidget::item, QTableWidget::item {{
    padding: 7px 9px;
    border-radius: 9px;
    color: {c('text')};
}}
QTreeWidget::item:hover, QTableWidget::item:hover {{ background: {a('text', 14)}; }}
QTreeWidget::item:selected, QTableWidget::item:selected {{
    background: {list_selected_bg};
    color: {c('text')};
}}
QTreeWidget::item:disabled {{ color: {a('text', 80)}; }}
QTreeWidget::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid {checkbox_border};
    background: {checkbox_bg};
}}
QTreeWidget::indicator:hover {{ border-color: {c('accent')}; }}
QTreeWidget::indicator:checked {{ background: {c('accent')}; border-color: {c('accent')}; image: url(__ICON_DIR__/check.svg); }}
QTreeWidget::indicator:disabled {{ border-color: {a('text', 26)}; background: {a('text', 10)}; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {list_border};
    padding: 6px 9px;
    color: {c('text_mute')};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.4px;
}}
QHeaderView::section:hover {{ color: {c('text')}; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
""")

    # ---- scrollbars -----------------------------------------------------
    add(f"""
/* ---- scrollbars ----------------------------------------------------- */
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {scroll_handle}; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {scroll_handle_hover}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; background: transparent; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {scroll_handle}; border-radius: 4px; min-width: 32px; }}
QScrollBar::handle:horizontal:hover {{ background: {scroll_handle_hover}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; background: transparent; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
""")

    # ---- footer, status pills, latency ---------------------------------
    add(f"""
/* ---- footer, status & latency -------------------------------------- */
QFrame#Footer {{ background: {footer_bg}; border: none; }}
QLabel#StatusPill {{
    border-radius: 14px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
    background: {status['stopped'][0]};
    border: 1px solid {status['stopped'][1]};
    color: {status['stopped'][2]};
}}
QLabel#StatusPill[state="connected"] {{ background: {status['connected'][0]}; border-color: {status['connected'][1]}; color: {status['connected'][2]}; }}
QLabel#StatusPill[state="starting"], QLabel#StatusPill[state="stopping"] {{ background: {status['starting'][0]}; border-color: {status['starting'][1]}; color: {status['starting'][2]}; }}
QLabel#StatusPill[state="error"] {{ background: {status['error'][0]}; border-color: {status['error'][1]}; color: {status['error'][2]}; }}
QLabel#StatusPill[state="stopped"] {{ background: {status['stopped'][0]}; border-color: {status['stopped'][1]}; color: {status['stopped'][2]}; }}

QFrame#LatencyBadge {{
    background: {status['stopped'][0]};
    border: 1px solid {status['stopped'][1]};
    border-radius: 11px;
}}
QFrame#LatencyBadge[state="fast"] {{ background: {status['connected'][0]}; border-color: {status['connected'][1]}; }}
QFrame#LatencyBadge[state="fair"] {{ background: {a('warn', 26)}; border-color: {a('warn', 58)}; }}
QFrame#LatencyBadge[state="slow"] {{ background: {a('warn', 34)}; border-color: {a('warn', 86)}; }}
QFrame#LatencyBadge[state="error"] {{ background: {status['error'][0]}; border-color: {status['error'][1]}; }}
QFrame#LatencyBadge[state="none"] {{ background: {status['stopped'][0]}; border-color: {status['stopped'][1]}; }}
QLabel#LatencyDot {{ background: {c('neutral')}; border-radius: 3px; }}
QLabel#LatencyDot[state="fast"] {{ background: {c('ok')}; }}
QLabel#LatencyDot[state="fair"], QLabel#LatencyDot[state="slow"] {{ background: {c('warn')}; }}
QLabel#LatencyDot[state="error"] {{ background: {c('error')}; }}
QLabel#LatencyValue {{ font-size: 16px; font-weight: 700; color: {c('text')}; }}
QLabel#LatencyUnit {{ font-size: 11px; font-weight: 600; color: {c('text_mute')}; padding-bottom: 1px; }}
QFrame#LatencyBadge[state="error"] QLabel#LatencyValue {{ color: {c('error')}; }}
QFrame#LatencyBadge[state="none"] QLabel#LatencyValue {{ color: {c('text_dim')}; }}
""")

    # ---- tooltips, menus, logs, popups ---------------------------------
    add(f"""
/* ---- tooltips, menus, logs ----------------------------------------- */
QToolTip {{
    background: {tooltip_bg};
    color: #f2f6fd;
    border: 1px solid {w(34)};
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 12px;
}}
QMenu {{
    background: {menu_bg};
    color: {c('text')};
    border: 1px solid {input_border};
    border-radius: 12px;
    padding: 6px;
}}
QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 7px; }}
QMenu::item:selected {{ background: {list_selected_bg}; color: {c('text')}; }}
QMenu::item:disabled {{ color: {a('text', 80)}; }}
QMenu::separator {{ height: 1px; background: {list_border}; margin: 5px 8px; }}
QPlainTextEdit#LogView {{
    font-family: {_MONO_STACK};
    font-size: 12px;
    background: {list_bg};
    border: 1px solid {list_border};
    border-radius: 14px;
    color: {c('text_dim')};
    padding: 10px;
}}
""")

    # ---- profiles, downloads and legacy selectors -----------------------
    add(f"""
/* ---- profiles ------------------------------------------------------- */
QFrame#ProfileCard {{
    background: {profile_card_bg};
    border: 1px solid {card_border};
    border-radius: 16px;
}}
QFrame#ProfileCard:hover {{ background: {profile_card_hover}; border-color: {a('accent', 95)}; }}
QFrame#ProfileCard[selected="true"] {{ background: {profile_card_selected}; border-color: {profile_card_selected_border}; }}
QFrame#ProfileCard[active="true"] {{ border-left: 3px solid {c('ok')}; }}
QLabel#ProfileDetailName {{ font-size: 18px; font-weight: 700; color: {c('text')}; }}
QLabel#ProfileDetailKind {{ font-size: 12px; color: {c('text_mute')}; }}
QLabel#ProfileIcon {{
    border-radius: 10px;
    background: {a('accent', 32)};
    color: {c('accent')};
    font-size: 14px;
    font-weight: 700;
}}
QLabel#ProfileIcon[kind="local"] {{ background: {a('text', 18)}; color: {c('text_dim')}; }}
QLabel#SelectionCheck {{
    background: {c('accent')};
    color: {chip_checked_text};
    border-radius: 9px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#ProfileChevron {{ color: {c('text_mute')}; font-size: 18px; font-weight: 600; }}
QLabel#ProfileName {{ font-size: 14px; font-weight: 600; color: {c('text')}; }}
QLabel#ProfileMeta {{ font-size: 11px; color: {c('text_mute')}; }}
QLabel#ProfileBadge {{
    background: {a('text', 14)};
    border: 1px solid {a('text', 26)};
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 10px;
    color: {c('text_dim')};
}}
QLabel#ProfileBadgeActive {{
    background: {a('ok', 28)};
    border: 1px solid {a('ok', 68)};
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 600;
    color: {c('ok')};
}}
QLabel#ProfileWarning {{ font-size: 11px; color: {c('warn')}; }}
QLabel#Hint[state="success"] {{ color: {c('ok')}; font-weight: 600; }}
QLabel#Hint[state="error"] {{ color: {c('error')}; font-weight: 600; }}

/* ---- legacy dashboard / proxies / segmented controls --------------- */
QFrame#Segmented {{ background: {segmented_bg}; border: 1px solid {list_border}; border-radius: 13px; }}
QPushButton#Segment {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 5px 14px;
    min-height: 18px;
    color: {c('text_dim')};
}}
QPushButton#Segment:hover {{ color: {c('text')}; background: {a('text', 14)}; }}
QPushButton#Segment:checked {{ background: {a('accent', 60)}; border-color: {a('accent', 86)}; color: {c('text')}; font-weight: 600; }}
QPushButton#Segment:disabled {{ color: {a('text', 76)}; background: transparent; }}
QPushButton#Segment:focus {{ border-color: {c('accent')}; }}
QFrame#ModeBar {{ background: transparent; border: none; }}
QFrame#HeroCard {{ background: {card_bg}; border: 1px solid {card_border}; border-radius: 20px; }}
QLabel#DetailLatency {{ font-size: 26px; font-weight: 700; color: {c('text')}; }}
QLabel#DetailLatency[state="fast"] {{ color: {c('ok')}; }}
QLabel#DetailLatency[state="warn"] {{ color: {c('warn')}; }}
QLabel#DetailLatency[state="slow"] {{ color: {c('warn')}; }}
QLabel#DetailLatency[state="error"] {{ color: {c('error')}; }}
QLabel#DetailLatency[state="none"] {{ color: {c('text_mute')}; }}
QLabel#InfoValue {{ font-size: 15px; font-weight: 600; color: {c('text')}; }}
QLabel#InfoSub {{ font-size: 11px; color: {c('text_mute')}; }}
QLabel#InfoBadge {{
    background: {a('accent', 30)};
    color: {c('accent')};
    border-radius: 10px;
    font-size: 10px;
    font-weight: 700;
}}
QLabel#InfoBadge[tone="green"] {{ background: {a('ok', 30)}; color: {c('ok')}; }}
QLabel#InfoBadge[tone="amber"] {{ background: {a('warn', 30)}; color: {c('warn')}; }}
QLabel#InfoBadge[tone="teal"] {{ background: {a('teal', 30)}; color: {c('teal')}; }}

/* ---- proxy list (legacy fallback; rich rows use the NodeCard delegate) */
QListWidget#ProxyList {{ background: {list_bg}; border: 1px solid {list_border}; border-radius: 18px; padding: 6px; outline: none; }}
QListView#RuleList {{ background: transparent; border: none; padding: 0; outline: 0; }}
QListWidget#GroupList {{
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
    outline: 0;
}}
QListWidget#GroupList::item {{ background: transparent; border: none; padding: 0; margin: 0; }}
QListWidget#GroupList::item:hover {{ background: transparent; }}
QListWidget#GroupList::item:selected {{ background: transparent; }}
QListWidget#ProxyList::item {{ padding: 10px 12px; border-radius: 11px; margin: 1px 0; color: {c('text_dim')}; }}
QListWidget#ProxyList::item:hover {{ background: {a('text', 14)}; color: {c('text')}; }}
QListWidget#ProxyList::item:selected {{ background: {list_selected_bg}; color: {c('text')}; }}
""")

    return "\n".join(parts).strip() + "\n"


def build_all() -> dict[str, str]:
    return {"dark": build("dark"), "light": build("light")}


__all__ = ["build", "build_all"]
