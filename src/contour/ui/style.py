"""Colours and the application style sheet."""

ACC = "#69e6ca"
INK = "#e9eef6"
SUB = "#9ba8ba"
COLORS = [ACC, "#b3a2ff", "#ff957d", "#f3f6fa"]
STYLE = """
QWidget {color:#e6ebf2; font: 14px 'Segoe UI';}
QWidget#main,QDialog,QMessageBox,QMenu {background:#10141b;}
QFrame#side {background:#151a23;border-right:1px solid #252c37;}
QFrame#card {background:#1a202b;border:1px solid #292f3c;border-radius:17px;}
QPushButton,QComboBox,QKeySequenceEdit,QLineEdit {background:#252e3c;border:1px solid #343e4f;border-radius:9px;padding:8px 12px;}
QPushButton:hover,QComboBox:hover,QMenu::item:selected {background:#334254;}
QPushButton:pressed {background:#425468;}
QPushButton:disabled {color:#5d6879;}
QPushButton#primary {background:#69e6ca;color:#0c2521;font-weight:650;border:0;padding:10px 17px;}
QPushButton#primary:hover {background:#93f4dc;}
QPushButton#tool {padding:8px 10px;}
QPushButton:focus,QComboBox:focus,QLineEdit:focus {border:1px solid #69e6ca;}
QPushButton#primary:focus {border:2px solid #e9eef6;padding:8px 15px;}
QWidget#plain {background:transparent;}
QKeySequenceEdit {border:0;background:transparent;padding:0;}
QKeySequenceEdit QLineEdit {min-height:20px;}
QPushButton#nav {border:0;background:transparent;text-align:left;color:#aeb9cb;padding:9px 16px;font-size:15px;}
QPushButton#nav:focus {border:1px solid #2f6059;}
QPushButton#nav:hover {background:#202735;}
QPushButton#nav:checked {background:#203b3c;color:#79ecd3;font-weight:600;}
QPushButton#tab:checked {background:#203b3c;border-color:#2f6059;color:#79ecd3;font-weight:600;}
QComboBox::drop-down {border:none;width:24px;}
QAbstractItemView {background:#242d3b;selection-background-color:#23534e;outline:none;}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:#343f50;}
QSlider::sub-page:horizontal {background:#66dbc1;border-radius:2px;}
QSlider::handle:horizontal {background:#a2f8e3;border:3px solid #61d7bc;width:10px;margin:-6px 0;border-radius:8px;}
QSlider {min-height:21px;}
QCheckBox {spacing:10px;padding:6px 0;}
QCheckBox::indicator {width:18px;height:18px;border:1px solid #516074;border-radius:6px;background:#202937;}
QCheckBox::indicator:checked {border:4px solid #2f6059;background:#75efd3;width:12px;height:12px;}
QProgressBar {background:#343f50;border:0;border-radius:3px;}
QProgressBar::chunk {background:#69e6ca;border-radius:3px;}
QToolTip {color:white;background:#273444;padding:5px;}
QMenu::item {padding:9px 24px;}
QPlainTextEdit {background:#101620;border:1px solid #292f3c;border-radius:9px;padding:8px;font:12px Consolas;}
QScrollArea {background:transparent;border:none;}
QScrollBar:vertical {background:transparent;width:10px;}
QScrollBar::handle:vertical {background:#374253;border-radius:5px;min-height:35px;}
QScrollBar::handle:vertical:hover {background:#516074;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
"""
