"""Application palette and dark surface overrides for Fusion widgets."""
from pathlib import Path
from PySide6.QtGui import QColor,QPalette
from PySide6.QtWidgets import QApplication

DARK = """
* { color:#e4edf1; }
QMainWindow,QDialog,#workspace {background:#111e26;}
QFrame#queue {background:#0c1920;}
QFrame#options,QFrame#foot,QFrame#empty {background:#182932;border-color:#334953;}
QFrame#line {background:#334953;}
QLabel#title,QLabel#big {color:#f2f8fa;}
QLabel#sub,QLabel#small {color:#abc1ca;}
QLabel#section {color:#93b7c4;}
QLabel#teal,QPushButton#link {color:#6fe3c3;}
QLabel#error {color:#ffa581;}
QPushButton {background:#243b45;border-color:#415b66;}
QPushButton:hover,QPushButton#link:hover {background:#284d51;border-color:#5ebaa7;}
QPushButton:pressed {background:#2f5a5b;}
QPushButton:disabled,QPushButton#primary:disabled {background:#1c3039;color:#8298a1;border-color:#314751;}
QPushButton#primary {background:#63dfbe;color:#0b2826;border-color:#63dfbe;}
QPushButton#primary:hover {background:#8becd4;color:#0b2826;}
QLineEdit,QPlainTextEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTableWidget {
    background:#0f1c24;color:#e2eef3;border-color:#3a525d;
    selection-background-color:#215753;selection-color:#f4ffff;
}
QComboBox QAbstractItemView,QMenu {background:#1b303b;color:#e2eef3;selection-background-color:#215753;selection-color:white;}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus {border-color:#5adaba;}
QHeaderView::section,QTableCornerButton::section {background:#253b46;color:#b2c9d2;}
QTableWidget::item {border-bottom:1px solid #223942;}
QCheckBox::indicator,QTableWidget::indicator {background:#13242c;border-color:#698791;}
QCheckBox::indicator:checked,QTableWidget::indicator:checked {background-color:#108571;border-color:#4cb7a1;}
QScrollBar::handle:vertical {background:#455e69;}
QProgressBar {background:#344a52;}
QToolTip {background:#28424e;color:#ffffff;border:1px solid #4e6c75;}
QComboBox::down-arrow,QSpinBox::down-arrow,QDoubleSpinBox::down-arrow {image:url(down_dark.svg);}
QSpinBox::up-arrow,QDoubleSpinBox::up-arrow {image:url(up_dark.svg);}
"""
COMMON = """
QTableWidget::indicator:indeterminate {background:#ecad4d;border:1px solid #c4872d;image:url(pending.svg);}
QFrame#decision {background:%s;border:1px solid %s;border-radius:8px;}
QFrame#decision QLabel {color:%s;font-size:13px;}
#queue QCheckBox {color:#daebef;}
"""

def set_theme(dark):
    app = QApplication.instance()
    palette = app.style().standardPalette()
    for role,light,night in (
        (QPalette.Window,'#f5f8f8','#111e26'), (QPalette.WindowText,'#193842','#e4edf1'),
        (QPalette.Text,'#193842','#e4edf1'), (QPalette.ButtonText,'#193842','#e4edf1'),
        (QPalette.Button,'#ffffff','#243b45'), (QPalette.Base,'#ffffff','#0f1c24'),
        (QPalette.AlternateBase,'#eff6f6','#162a34'), (QPalette.Highlight,'#067965','#215753'),
        (QPalette.HighlightedText,'#ffffff','#ffffff'),(QPalette.PlaceholderText,'#667f88','#91aab5')):
        palette.setColor(role,QColor(night if dark else light))
    app.setPalette(palette)
    style = Path(__file__).with_name('theme.qss').read_text(encoding='utf8')
    banner = ('#3d3322','#745a30','#ffdc9c') if dark else ('#fff6df','#ead4a0','#674715')
    app.setStyleSheet((style+(DARK if dark else '')+COMMON%banner).replace('url(','url(art:'))
