"""Application palette and dark surface overrides for Fusion widgets."""
from pathlib import Path
from PySide6.QtGui import QColor,QPalette,QPainter,QPixmap,QIcon
from PySide6.QtCore import Qt,QSize
from PySide6.QtWidgets import QApplication,QComboBox

class ThemePicker(QComboBox):
    def __init__(self):
        super().__init__()
        self.setObjectName('themes')
        self.setAccessibleName('Theme')
        self.setToolTip('Choose Light, Dark or Harbor')
        self.setIconSize(QSize(22,18))
        self.setFixedWidth(130)
        for name,base,accent in [('Light','#ffffff','#557fea'),('Dark','#121c26','#99acd7'),
                                 ('Harbor','#123644','#59dfbf')]:
            swatch = QPixmap(44,36)
            swatch.setDevicePixelRatio(2)
            swatch.fill(Qt.transparent)
            p = QPainter(swatch)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QColor('#8da8b9'))
            p.setBrush(QColor(base))
            p.drawEllipse(1,1,15,15)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(accent))
            p.drawEllipse(9,5,11,11)
            p.end()
            self.addItem(QIcon(swatch),name)

    def wheelEvent(self,event):
        event.ignore()

LIGHT = """
QMainWindow,QDialog,#workspace {background:#f8faff;}
QFrame#queue {background:#eaf0fa;border-right:1px solid #d4deed;}
#queue QLabel,#queue QLabel#section {color:#516784;}
#queue QLabel#brand {color:#152b4b;}
#queue QListWidget::item {color:#213b5e;}
#queue QListWidget::item:selected {background:#cddff9;color:#152b4b;}
#queue QPushButton {background:white;color:#26405e;border-color:#c9d7ea;}
#queue QPushButton:hover {background:#e0ebfd;}
#queue QPushButton:disabled,#queue QPushButton#link:disabled {color:#8698ad;}
#queue QPushButton#link {color:#355a90;background:transparent;}
#queue QPushButton#add,QPushButton#primary {background:#315fc4;color:white;border-color:#315fc4;}
#queue QPushButton#add:hover,QPushButton#primary:hover {background:#264d9f;}
#queue QPushButton#add:disabled,QPushButton#primary:disabled {background:#dbe3f1;color:#697e99;border-color:#dbe3f1;}
QPushButton#link,QLabel#teal {color:#2859b5;}
QPushButton#link:hover {background:#dfebfe;}
QTableWidget {selection-background-color:#dceaff;selection-color:#203955;}
QHeaderView::section {background:#edf2fb;color:#435f85;}
QCheckBox::indicator:checked,QTableWidget::indicator:checked {background-color:#315fc4;border-color:#315fc4;}
QProgressBar::chunk {background:#315fc4;}
"""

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
#queue QComboBox#themes {border-radius:14px;padding:4px 8px;font-weight:600;font-size:13px;}
#queue QComboBox#themes QAbstractItemView::item {min-height:30px;padding:3px;}
"""

def set_theme(name):
    dark = name=='Dark'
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
    style += {'Dark':DARK,'Light':LIGHT}.get(name,'')
    if name!='Light':
        style += """
        #queue QComboBox#themes {background:#203c49;color:#eaf8fb;border-color:#476673;}
        #queue QComboBox#themes:hover {border-color:#60cfb2;}
        #queue QComboBox#themes::down-arrow {image:url(down_dark.svg);}
        """
    app.setStyleSheet((style+COMMON%banner).replace('url(','url(art:'))
