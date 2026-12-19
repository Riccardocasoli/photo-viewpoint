"""Persistent frame and leader appearance for a map/layer callout collection."""
import json
from qgis.core import (QgsLayoutItemPicture, QgsLayoutItemPolyline, QgsLayoutItemLabel,
    QgsLayoutMeasurement, QgsLineSymbol)
from qgis.gui import QgsSymbolSelectorDialog
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QCheckBox,
    QDoubleSpinBox, QDialogButtonBox, QLabel, QPushButton, QColorDialog)
from .i18n import tr

KEY = 'prese_fotografiche/layout_style/'


class ColorChoice(QPushButton):
    """Use a modal color dialog even inside another modal QGIS dialog."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self._color=QColor('white')
        self.clicked.connect(self.choose)

    def setColor(self,color):
        self._color=QColor(color)
        self.setText(tr('{color} · {opacity}% opacity').format(color=color.name(),opacity=round(color.alphaF()*100)))

    def color(self):
        return QColor(self._color)

    def choose(self):
        dialog=QColorDialog(self._color,self)
        dialog.setWindowTitle(tr('Choose color and opacity'))
        dialog.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel,True)
        dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog,True)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.setColor(dialog.selectedColor())


class LineChoice(QPushButton):
    """Own the symbol and explicitly open QGIS's full modal symbol editor."""
    acceptedSymbol = pyqtSignal()

    def __init__(self,layer,parent=None):
        super().__init__(parent)
        self.layer=layer
        self._symbol=QgsLineSymbol.createSimple({})
        self.setText(tr('Edit line…'))
        self.clicked.connect(self.choose)

    def setSymbol(self,symbol):
        self._symbol=symbol.clone()
        from qgis.core import QgsSymbolLayerUtils
        from qgis.PyQt.QtCore import QSize
        self.setIcon(QgsSymbolLayerUtils.symbolPreviewIcon(self._symbol,QSize(100,24)))
        self.setIconSize(QSize(100,24))

    def symbol(self):
        return self._symbol

    def choose(self):
        from qgis.core import QgsStyle
        candidate=self._symbol.clone()
        dialog=QgsSymbolSelectorDialog(candidate,QgsStyle.defaultStyle(),self.layer,self)
        dialog.setWindowTitle(tr('Photo–viewpoint leader'))
        if dialog.exec()==QDialog.DialogCode.Accepted and dialog.symbol():
            self.setSymbol(dialog.symbol())
            self.acceptedSymbol.emit()


def load_style(map_item, layer):
    try:
        value = json.loads(map_item.customProperty(KEY + layer.id(), '{}'))
        return value if isinstance(value, dict) else {}
    except (TypeError, ValueError):
        return {}


def line_symbol(style):
    if style.get('line_xml'):
        from qgis.core import QgsSymbolLayerUtils, QgsReadWriteContext
        from qgis.PyQt.QtXml import QDomDocument
        document=QDomDocument()
        document.setContent(style['line_xml'])
        symbol=QgsSymbolLayerUtils.loadSymbol(document.documentElement(),QgsReadWriteContext())
        if isinstance(symbol,QgsLineSymbol):return symbol
    return QgsLineSymbol.createSimple(style.get('line',{'line_color':'70,85,95','line_width':'0.25'}))


def apply_style(picture, line, style, caption=None):
    # Empty settings preserve the historical appearance.
    if not style:
        return
    if picture is not None:
        picture.setFrameEnabled(style.get('frame', True))
        picture.setFrameStrokeColor(QColor(style.get('frame_color', '#ff000000')))
        picture.setFrameStrokeWidth(QgsLayoutMeasurement(float(style.get('frame_width', 0.3))))
        picture.setBackgroundEnabled(style.get('background', True))
        picture.setBackgroundColor(QColor(style.get('background_color', '#ffffffff')))
    if line is not None:
        line.setSymbol(line_symbol(style))
    if caption is not None and 'caption_background' in style:
        background=QColor(style['caption_background'])
        caption.setBackgroundColor(background)
        caption.setBackgroundEnabled(background.alpha()>0)
        caption.refreshBackgroundColor()
        caption.invalidateCache()
        caption.update()
    if picture is not None:
        picture.refreshFrame()
        picture.refreshBackgroundColor()
    for item in (picture,line):
        if item is not None:
            item.invalidateCache()
            item.update()


def save_line_symbol(symbol):
    from qgis.core import QgsSymbolLayerUtils, QgsReadWriteContext
    from qgis.PyQt.QtXml import QDomDocument
    document=QDomDocument()
    document.appendChild(QgsSymbolLayerUtils.saveSymbol('leader',symbol,document,QgsReadWriteContext()))
    return document.toString()


def apply_line_now(layout,map_item,layer,symbol):
    """Apply every tagged leader, including duplicated frames and orphan leaders."""
    from .layout_photos import TAG,LAYER
    style=load_style(map_item,layer)
    style['line_xml']=save_line_symbol(symbol)
    lines=[item for item in layout.items() if isinstance(item,QgsLayoutItemPolyline)
           and item.customProperty(TAG,'')==map_item.uuid()
           and item.customProperty(LAYER,'')==layer.id()]
    undo=layout.undoStack();undo.beginMacro(tr('Photo leader style'))
    try:
        for line in lines:
            line.beginCommand(tr('Photo leader style'))
            apply_style(None,line,style)
            line.endCommand()
        map_item.beginCommand(tr('Photo style settings'))
        map_item.setCustomProperty(KEY+layer.id(),json.dumps(style))
        map_item.endCommand()
    finally:undo.endMacro()
    layout.refresh()
    return len(lines)


def style_items(layout, map_item, layer, style):
    from .layout_photos import TAG, ROLE, LAYER, FID
    items = [item for item in layout.items() if hasattr(item, 'customProperty')
             and item.customProperty(TAG, '') == map_item.uuid()
             and item.customProperty(LAYER, '') == layer.id()]
    undo = layout.undoStack(); undo.beginMacro(tr('Photo frame and leader style'))
    try:
        for item in items:
            if not isinstance(item,(QgsLayoutItemPicture,QgsLayoutItemPolyline,QgsLayoutItemLabel)):
                continue
            item.beginCommand(tr('Photo frame and leader style'))
            apply_style(item if isinstance(item,QgsLayoutItemPicture) else None,
                        item if isinstance(item,QgsLayoutItemPolyline) else None,
                        style,item if isinstance(item,QgsLayoutItemLabel) else None)
            item.endCommand()
        # Store as an undoable command on the map item too.
        map_item.beginCommand(tr('Photo style settings'))
        map_item.setCustomProperty(KEY + layer.id(), json.dumps(style))
        caption_key='prese_fotografiche/caption_options/'+layer.id()
        try:caption_options=json.loads(map_item.customProperty(caption_key,'{}'))
        except (ValueError,TypeError):caption_options={}
        if not isinstance(caption_options,dict):caption_options={}
        caption_options['background']=style['caption_background']
        map_item.setCustomProperty(caption_key,json.dumps(caption_options))
        map_item.endCommand()
    finally:
        undo.endMacro()
    layout.refresh()


class LayoutStyle(QDialog):
    def __init__(self, map_item, layer, parent, caption_options=None):
        super().__init__(parent)
        self.map_item, self.layer = map_item, layer
        self.setWindowTitle(tr('Photo frame and leader style'))
        outer = QVBoxLayout(self)
        note = QLabel(tr('Apply to the photos and leaders generated for the selected map and layer. The same style is used on the next Generate / Update.'), self)
        note.setWordWrap(True); outer.addWidget(note)
        form = QFormLayout(); outer.addLayout(form)
        settings = load_style(map_item, layer)
        self.frame = QCheckBox(tr('Show frame'), self); self.frame.setChecked(settings.get('frame', True)); form.addRow(self.frame)
        self.color = ColorChoice(self)
        self.color.setColor(QColor(settings.get('frame_color', '#ff000000'))); form.addRow(tr('Frame color:'), self.color)
        self.width = QDoubleSpinBox(self); self.width.setRange(0.01, 10); self.width.setDecimals(2)
        self.width.setValue(settings.get('frame_width', 0.3)); form.addRow(tr('Frame width (mm):'), self.width)
        self.background = QCheckBox(tr('Show photo background'), self); self.background.setChecked(settings.get('background', True)); form.addRow(self.background)
        self.bg_color = ColorChoice(self)
        self.bg_color.setColor(QColor(settings.get('background_color', '#ffffffff'))); form.addRow(tr('Photo background color:'), self.bg_color)
        if caption_options is None:
            try:caption_options=json.loads(map_item.customProperty('prese_fotografiche/caption_options/'+layer.id(),'{}'))
            except (ValueError,TypeError):caption_options={}
        if not isinstance(caption_options,dict):caption_options={}
        self.caption_color=ColorChoice(self)
        self.caption_color.setColor(QColor(caption_options.get('background',settings.get('caption_background','#00ffffff'))))
        form.addRow(tr('Caption background / opacity:'),self.caption_color)
        self.line = LineChoice(layer,self)
        self.line.setSymbol(line_symbol(settings))
        self.line.acceptedSymbol.connect(self.apply_line)
        self.line_status=QLabel(tr('OK in the line editor applies the line immediately. Use Apply for frame and background changes.'),self)
        self.line_status.setWordWrap(True)
        form.addRow(tr('Photo–viewpoint leader:'), self.line)
        form.addRow(self.line_status)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('Apply'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Close'))
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); outer.addWidget(buttons)

    def values(self):
        line_xml=save_line_symbol(self.line.symbol())
        return dict(frame=self.frame.isChecked(), frame_color=self.color.color().name(QColor.NameFormat.HexArgb),
            frame_width=self.width.value(), background=self.background.isChecked(),
            background_color=self.bg_color.color().name(QColor.NameFormat.HexArgb),
            caption_background=self.caption_color.color().name(QColor.NameFormat.HexArgb), line_xml=line_xml)

    def apply_line(self):
        count=apply_line_now(self.map_item.layout(),self.map_item,self.layer,self.line.symbol())
        self.line_status.setText(tr('Line applied to %d connection(s). Save the project to keep it.') % count)

    def accept(self):
        style_items(self.map_item.layout(), self.map_item, self.layer, self.values())
        super().accept()
