"""Review presentation. The table stores only the text allowed for display."""
from bisect import bisect_left
from dataclasses import dataclass
import html
import re
import unicodedata
from PySide6.QtCore import Qt,QPointF,QSize,QObject,QEvent
from PySide6.QtGui import QFont,QColor,QTextLayout,QTextOption,QTextCharFormat
from PySide6.QtWidgets import (QStyledItemDelegate,QStyleOptionViewItem,QStyle,
                               QApplication,QWidget,QToolTip)
import audio_engine as audio

TOKEN = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
BOLD = Qt.UserRole
HIGHLIGHT = Qt.UserRole + 1
OCCURRENCE = Qt.UserRole + 2

def normalized(text):
    return unicodedata.normalize('NFKC',text)

def mask_ranges(text,spans,partial=False):
    if not spans:
        return text
    chars = list(text)
    for a,b in spans:
        if partial:
            # A contraction's apostrophe does not count toward the four-letter threshold.
            if sum(c.isalnum() for c in text[a:b])>3:
                b -= 1
            a += 1
        chars[a:b] = '*'*(b-a)
    return ''.join(chars)

def masked_text(text,tree):
    """Mask non-transcript display strings such as file names and their tooltips."""
    text = normalized(text)
    pieces = list(TOKEN.finditer(text))
    index = [(m.group().casefold().replace('’',"'"),0) for m in pieces]
    spans = (pieces[i].span() for start,end,_ in audio.phrase_ranges([('',0,0)],tree,index)
             for i in range(start,end+1))
    return mask_ranges(text,spans)

@dataclass
class Cell:
    raw: str
    masked: str
    partial: str
    bold: list
    occurrence: list

    def highlights(self,pattern,mask):
        if not pattern:
            return []
        spans = [m.span() for m in pattern.finditer(self.raw)]
        if mask and self.masked!=self.raw:
            spans.extend(m.span() for m in pattern.finditer(self.masked) if m.span() not in spans)
        return spans

    def display(self,item,mask):
        visible = self.masked if mask else self.raw
        item.setText(visible)
        item.setToolTip('<qt>'+html.escape(visible)+'</qt>')
        item.setData(BOLD,self.bold)
        item.setData(OCCURRENCE,self.occurrence)

class ReviewIndex:
    """Mark the whole transcript once so neighboring and partially visible phrases stay covered."""
    def __init__(self,track,tree):
        self.sensitive = set()
        self.times = []
        self.rows = []
        words,index = track.words,track.index
        active = set()
        for hit in track.hits:
            if hit.source:
                a,b = hit.source
                active.update(range(a,b+1))
        for a,b,_ in audio.phrase_ranges(words,tree,index):
            self.sensitive.update(range(a,b+1))
            start,end = words[index[a][1]][1],words[index[b][1]][2]
            self.times.append(((a,b),start,max(start+.05,end)))
        for hit in track.hits:
            first = hit.source[0]
            word = max(0,index[first][1]-5)
            start = bisect_left(index,word,key=lambda item:item[1])
            row = []
            for text,offset,is_label in [(hit.label,first,True),(hit.context,start,False)]:
                text = normalized(text)
                hidden,bold,occurrence = [],[],[]
                for pos,m in enumerate(TOKEN.finditer(text),offset):
                    if pos in self.sensitive:
                        hidden.append(m.span())
                    if pos in active:
                        bold.append(m.span())
                    if not is_label and first<=pos<=hit.source[1]:
                        occurrence.append(m.span())
                if is_label:
                    bold = [(0,len(text))]
                masked = mask_ranges(text,hidden)
                partial = mask_ranges(text,hidden,partial=True)
                row.append(Cell(text,masked,partial,bold,occurrence))
            self.rows.append(row)

    def quiet_intervals(self,track):
        # Unchecking an export does not disable listening protection.
        adjusted = {h.source:(h.start,h.end) for h in track.hits if h.original}
        spans = sorted(adjusted.get(src,(a,b)) for src,a,b in self.times)
        out = []
        for a,b in spans:
            if out and out[-1][1]>=a:
                out[-1] = (out[-1][0],max(out[-1][1],b))
            else:
                out.append((a,b))
        return out

class RowPeek(QObject):
    """Follow the pointer independently of keyboard focus and the selected edit."""
    def __init__(self,window):
        super().__init__(window)
        self.window = window
        self.table = window.table
        self.viewport = self.table.viewport()
        self.position = None
        self.alt = False
        self.ctrl = False
        self.table.setMouseTracking(True)
        self.table.verticalScrollBar().valueChanged.connect(self.update_row)
        # Alt may be pressed or released while another control (e.g. Find) has focus.
        QApplication.instance().installEventFilter(self)

    def clear(self):
        self.position = None
        self.alt = False
        self.ctrl = False
        self.update_row()

    def update_row(self):
        w = self.window
        row = -1
        if (self.position is not None and w.mask.isChecked() and self.table.isEnabled()
                and self.viewport.rect().contains(self.position)):
            row = self.table.indexAt(self.position).row()
        reveal = row if self.alt else -1
        full = reveal>=0 and self.ctrl
        previous = w.delegate.revealed
        if reveal != previous or full != w.delegate.full:
            w.delegate.revealed = reveal
            w.delegate.full = full
            if reveal >= 0:
                QToolTip.hideText()
            for i in {previous,reveal}:
                if 0<=i<self.table.rowCount():
                    self.viewport.update(0,self.table.rowViewportPosition(i),
                                         self.viewport.width(),self.table.rowHeight(i))
        if row<0:
            w.status.setCurrentWidget(w.message)
        else:
            if full:
                hint = 'Release Ctrl for a hint or Alt to mask.'
            elif self.alt:
                hint = 'Add Ctrl to reveal all. Release Alt to mask.'
            elif self.ctrl:
                hint = 'Add Alt to reveal the full row.'
            else:
                hint = 'Hold Alt to see first and last letters.'
            w.hover_help.setText(hint)
            w.status.setCurrentWidget(w.hover_help)

    def eventFilter(self,obj,event):
        kind = event.type()
        if obj is self.viewport:
            if kind in (QEvent.MouseMove,QEvent.Enter):
                self.position = event.position().toPoint()
                if self.window.isActiveWindow():
                    self.alt = bool(event.modifiers() & Qt.AltModifier)
                    self.ctrl = bool(event.modifiers() & Qt.ControlModifier)
                self.update_row()
            elif kind in (QEvent.Leave,QEvent.Hide,QEvent.EnabledChange,QEvent.FocusOut):
                self.clear()
            elif kind==QEvent.ToolTip and self.window.delegate.revealed>=0:
                return True
        if kind in (QEvent.KeyPress,QEvent.KeyRelease) and event.key() in (Qt.Key_Alt,Qt.Key_Control):
            pressed = kind==QEvent.KeyPress
            is_alt = event.key()==Qt.Key_Alt
            if (not event.isAutoRepeat() and pressed!=(self.alt if is_alt else self.ctrl) and
                    (not pressed or (isinstance(obj,QWidget) and obj.window() is self.window))):
                if is_alt:
                    self.alt = pressed
                else:
                    self.ctrl = pressed
                self.update_row()
        elif (kind==QEvent.ApplicationDeactivate
              or (obj is self.window and kind in (QEvent.WindowDeactivate,QEvent.Hide))
              or (kind==QEvent.FocusOut and isinstance(obj,QWidget) and obj.window() is self.window)):
            self.clear()
        return False

class ReviewDelegate(QStyledItemDelegate):
    """Wrap and style the text without putting HTML or the raw transcript into the model."""
    revealed = -1
    full = False
    rows = ()

    def displayed_text(self,index):
        if index.row()==self.revealed and 0<=index.row()<len(self.rows):
            cell = self.rows[index.row()][index.column()-2]
            return cell.raw if self.full else cell.partial
        return index.data() or ''

    def layout_for(self,option,index,text):
        layout = QTextLayout(text,option.font)
        style = QTextOption()
        style.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(style)
        ranges = []
        bold = index.data(BOLD) or []
        lit = index.data(HIGHLIGHT) or []
        occurrence = index.data(OCCURRENCE) or []
        # Qt indexes UTF-16 code units. Python indexes Unicode code points.
        def units(i):
            return len(text[:i].encode('utf-16-le'))//2
        boundaries = sorted({i for span in bold+lit+occurrence for i in span})
        for left,right in zip(boundaries,boundaries[1:]):
            fmt = QTextCharFormat()
            if any(a<=left<b for a,b in bold):
                fmt.setFontWeight(QFont.Bold)
            if any(a<=left<b for a,b in occurrence):
                fmt.setFontUnderline(True)
                fmt.setUnderlineColor(QColor('#64dfbd' if option.palette.base().color().lightness()<128 else '#087965'))
            if any(a<=left<b for a,b in lit):
                fmt.setBackground(QColor('#ffdf79'))
                fmt.setForeground(QColor('#302509'))
            piece = QTextLayout.FormatRange()
            piece.start,piece.length,piece.format = units(left),units(right)-units(left),fmt
            ranges.append(piece)
        layout.setFormats(ranges)
        width = max(24,self.parent().columnWidth(index.column())-16)
        y = 0
        layout.beginLayout()
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(width)
            line.setPosition(QPointF(0,y))
            y += line.height()
        layout.endLayout()
        return layout,y

    def sizeHint(self,option,index):
        # Reserve all three heights to prevent wrapping from moving the hovered row.
        versions = {index.data() or ''}
        if 0<=index.row()<len(self.rows):
            cell = self.rows[index.row()][index.column()-2]
            if cell.raw!=index.data():
                versions.update((cell.partial,cell.raw))
        height = max(self.layout_for(option,index,text)[1] for text in versions)
        return QSize(100,max(37,int(height)+16))

    def paint(self,painter,option,index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt,index)
        opt.text = ''
        painter.save()
        painter.setClipRect(opt.rect)
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem,opt,painter,opt.widget)
        layout,height = self.layout_for(opt,index,self.displayed_text(index))
        painter.setPen(opt.palette.text().color())
        layout.draw(painter,QPointF(opt.rect.x()+8,opt.rect.y()+(opt.rect.height()-height)/2))
        painter.restore()
