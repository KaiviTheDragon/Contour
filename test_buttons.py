import sys
from contour import QApplication,Main,QPointF,Qt
from PySide6.QtTest import QTest

if __name__=='__main__':
    sys.argv.append('--test')
    app=QApplication(sys.argv)
    win=Main()
    win.timer.stop()
    win.auto.stop()
    win.isActiveWindow=lambda: True
    assert win.index==7
    assert win.brush.parentWidget() and win.pages.widget(0).isAncestorOf(win.brush)
    assert win.s['keys'] is not win.localKeys()
    win.assign('keys',7,'Ctrl+F')
    assert win.localKeys()[7]=='Ctrl+Z'
    win.assign('keys',7,'Ctrl+Z')
    win.go(0)
    def press(mask):
        win.report(bytes.fromhex('ee 01 08 04 00 00 00')+bytes([mask])+bytes(9))
    for i in range(3):
        win.pad.point(QPointF(50,50),1,True)
        win.pad.finish()
    press(128);press(128);press(0)
    assert len(win.pad.lines)==2
    QTest.keyClick(win.brush,Qt.Key_Z,Qt.ControlModifier)
    assert len(win.pad.lines)==2
    press(128);press(0)
    assert len(win.pad.lines)==1
    press(64);press(0)
    assert len(win.pad.lines)==2
    win.lastInput.clear()
    QTest.keyClick(win.brush,Qt.Key_Z,Qt.ControlModifier)
    assert len(win.pad.lines)==1
    win.report(bytes.fromhex('ee 01 0a 01 30 43 30 a1 13 00 00 00 00 00 00 00 00'))
    assert win.pad.erase and win.s['keys'][8]=='E'
    menus=[]
    win.quickMenu=lambda:menus.append(True)
    for flags in (0x10,0x12,0x13,0x12,0x10):
        win.report(bytes.fromhex('ee 01 0a 01')+bytes([flags])+bytes(12))
    assert menus==[True] and win.s['keys'][9]=='Space'
    # Brush contact, accidental barrel event at full pressure, then tip up.
    def point(flags,value):
        win.report(bytes.fromhex('ee 01 0a 01')+bytes([flags])+bytes(4)+value.to_bytes(2,'little')+bytes(6))
    from unittest.mock import patch
    with patch.object(win,'trigger') as trigger:
        point(0x11,1024);point(0x13,8191);point(0x12,0);point(0x10,0)
        trigger.assert_not_called()
        point(0x12,0);point(0x13,8191);point(0x10,0)
        trigger.assert_called_once_with(9,'tablet')
    print('PASS: no pan during contact, deliberate upper button retained')
    win.go(1)
    for i in range(8):
        press(1<<i);press(0)
        assert str(i+1) in win.buttonInfo.text()
    assert len(win.pad.lines)==1
    print('PASS: 8 HID keys, undo, redo, held button, keyboard and duplicate suppression')
