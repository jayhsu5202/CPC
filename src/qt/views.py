"""Painted lists: no per-product widgets; pixel scrolling and smooth wheel."""
from functools import lru_cache
from PySide6.QtCore import QEvent, QEasingCurve, QPersistentModelIndex, QPropertyAnimation, QRect, QSize, Qt, Signal
from PySide6.QtGui import QFontMetrics, QPainter, QPen, QStaticText, QTransform
from PySide6.QtWidgets import QAbstractItemView, QApplication, QListView, QStyle, QStyledItemDelegate, QStyleOptionButton
from .list_models import ROW_ROLE
from .theme import colour, font


@lru_cache(maxsize=8192)
def prepared_text(value, width, size, bold, mono):
    face = font(size, bold, mono)
    value = QFontMetrics(face).elidedText(value, Qt.TextElideMode.ElideRight, max(0, width))
    result = QStaticText(value)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.prepare(QTransform(), face)
    return result


def text(painter, rect, value, size=9, bold=False, color='text', right=False, mono=False):
    painter.setFont(font(size, bold, mono))
    painter.setPen(colour(color))
    value = prepared_text(str(value), rect.width(), size, bold, mono)
    x = rect.x() + rect.width() - value.size().width() if right else rect.x()
    painter.drawStaticText(x, rect.y() + (rect.height()-value.size().height())/2, value)


def button(painter, rect, label, primary=False):
    painter.setPen(QPen(colour('primary' if primary else 'border')))
    painter.setBrush(colour('primary' if primary else 'panel'))
    painter.drawRoundedRect(rect.adjusted(0, 0, -1, -1), 2, 2)
    painter.setFont(font(10, True))
    painter.setPen(colour('panel' if primary else 'text'))
    label = prepared_text(label, rect.width(), 10, True, False)
    painter.drawStaticText(rect.x()+(rect.width()-label.size().width())/2, rect.y()+(rect.height()-label.size().height())/2, label)


class SmoothListView(QListView):
    """Animate mouse notches; trackpad pixel deltas remain immediate."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setMouseTracking(True)
        self.setSpacing(0)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.verticalScrollBar().setSingleStep(46)
        self.animation = QPropertyAnimation(self.verticalScrollBar(), b'value', self)
        self.animation.setDuration(100)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._target = 0
        self._wheel_remainder = 0.0
        self.empty_message = ''
        self.verticalScrollBar().sliderPressed.connect(self.stop_scroll)
        self.verticalScrollBar().actionTriggered.connect(lambda *_: self.stop_scroll())
        self.verticalScrollBar().rangeChanged.connect(lambda *_: self.stop_scroll())

    def stop_scroll(self):
        if hasattr(self, 'animation'):
            self.animation.stop()
        self._target = self.verticalScrollBar().value()
        self._wheel_remainder = 0.0

    def wheelEvent(self, event):
        bar = self.verticalScrollBar()
        if event.pixelDelta().y():
            self.stop_scroll()
            bar.setValue(bar.value() - event.pixelDelta().y())
        elif event.angleDelta().y():
            if self.animation.state() != QPropertyAnimation.State.Running:
                self._target = bar.value()
            movement = self._wheel_remainder - event.angleDelta().y() * 46 / 120
            pixels = int(movement)
            self._wheel_remainder = movement - pixels
            self._target = max(bar.minimum(), min(bar.maximum(), self._target + pixels))
            self.animation.stop()
            self.animation.setStartValue(bar.value())
            self.animation.setEndValue(self._target)
            self.animation.start()
        else:
            event.ignore()
            return
        event.accept()

    def keyPressEvent(self, event):
        self.stop_scroll()
        super().keyPressEvent(event)

    def scrollTo(self, index, hint=QAbstractItemView.ScrollHint.EnsureVisible):
        self.stop_scroll()
        super().scrollTo(index, hint)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.empty_message and self.model() is not None and self.model().rowCount() == 0:
            painter = QPainter(self.viewport())
            painter.setFont(font(8))
            painter.setPen(colour('sub'))
            painter.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, self.empty_message)


class ProductListView(SmoothListView):
    def keyPressEvent(self, event):
        index = self.currentIndex()
        if index.isValid() and index.data(ROW_ROLE)['kind'] == 'product':
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                row = index.data(ROW_ROLE)
                self.itemDelegate().add_requested.emit(row['category'], row['product'])
                event.accept()
                return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if index.isValid() and event.button() == Qt.MouseButton.LeftButton:
            row = index.data(ROW_ROLE)
            check, plus = ProductDelegate.controls(self.visualRect(index))
            if row['kind'] == 'product' and not any(rect.contains(event.position().toPoint()) for rect in (check, plus)):
                self.itemDelegate().add_requested.emit(row['category'], row['product'])
                event.accept()
                return
        super().mouseDoubleClickEvent(event)


class BaseDelegate(QStyledItemDelegate):
    def clicked_control(self, event, index, controls):
        if event.type() not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease):
            return None
        if event.button() != Qt.MouseButton.LeftButton:
            return None
        action = next((name for name, rect in controls.items() if rect.contains(event.position().toPoint())), None)
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self._pressed = (QPersistentModelIndex(index), action) if action else None
            return None
        pressed = getattr(self, '_pressed', None)
        self._pressed = None
        return action if action and pressed == (QPersistentModelIndex(index), action) else None

    def paint(self, painter, option, index):
        row = index.data(ROW_ROLE)
        painter.save()
        painter.setClipRect(option.rect)
        self.paint_row(painter, option, index, row)
        if option.state & QStyle.StateFlag.State_HasFocus and row['kind'] not in ('group', 'note'):
            painter.setPen(QPen(colour('primary'), 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(option.rect.adjusted(1, 1, -2, -2))
        painter.restore()

    def paint_group(self, painter, rect, row):
        painter.fillRect(rect, colour('group_bg'))
        painter.setPen(colour('border'))
        painter.drawLine(rect.topLeft(), rect.topRight())
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        text(painter, rect.adjusted(10, 0, -72, 0), '▸ ' + row['label'], bold=True)
        text(painter, QRect(rect.right()-65, rect.y(), 55, rect.height()), f"{row['count']} 件", size=8, color='sub', right=True)


class ProductDelegate(BaseDelegate):
    add_requested = Signal(object, object)

    @staticmethod
    def controls(rect):
        return QRect(rect.x()+4, rect.y()+13, 20, 20), QRect(rect.x()+26, rect.y()+8, 32, 30)

    def sizeHint(self, option, index):
        return QSize(200, {'group':28, 'note':24, 'product':46}[index.data(ROW_ROLE)['kind']])

    def paint_row(self, painter, option, index, row):
        rect = option.rect
        if row['kind'] == 'group':
            self.paint_group(painter, rect, row)
            return
        if row['kind'] == 'note':
            painter.fillRect(rect, colour('group_bg'))
            product = row['product']
            label = product.name
            if product.status in ('無貨', '停售', '價格待確認'):
                label = f'[{product.status}] {label}'
            text(painter, rect.adjusted(62, 0, -8, 0), label, bold=True)
            return
        painter.fillRect(rect, colour('header_bg' if option.state & QStyle.StateFlag.State_MouseOver else 'panel'))
        check, plus = self.controls(rect)
        check_option = QStyleOptionButton()
        check_option.rect = check
        check_option.state = QStyle.StateFlag.State_Enabled | (QStyle.StateFlag.State_On if index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked else QStyle.StateFlag.State_Off)
        QApplication.style().drawControl(QStyle.ControlElement.CE_CheckBox, check_option, painter)
        button(painter, plus, '+', primary=True)
        product = row['product']
        width = max(1, rect.width()-62-118-10)
        text(painter, QRect(rect.x()+62, rect.y()+2, width, 23), product.name, size=10, bold=True)
        text(painter, QRect(rect.x()+62, rect.y()+25, width, 17), product.group, size=8, color='sub')
        text(painter, QRect(rect.right()-124, rect.y(), 118, 46), f'${product.price:,}', size=12, bold=True, right=True, mono=True)

    def editorEvent(self, event, model, option, index):
        row = index.data(ROW_ROLE)
        if row['kind'] != 'product':
            return False
        check, plus = self.controls(option.rect)
        action = self.clicked_control(event, index, {'check': check, 'plus': plus})
        if action == 'check':
            checked = index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked
            return model.setData(index, Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
        if action == 'plus':
            self.add_requested.emit(row['category'], row['product'])
            return True
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Space:
                checked = index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked
                return model.setData(index, Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.add_requested.emit(row['category'], row['product'])
                return True
        return False


class CategoryDelegate(BaseDelegate):
    def sizeHint(self, option, index):
        return QSize(220, 44)

    def paint_row(self, painter, option, index, row):
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.fillRect(rect, colour('active' if selected else 'header_bg' if option.state & QStyle.StateFlag.State_MouseOver else 'panel'))
        if selected:
            painter.fillRect(QRect(rect.x(), rect.y(), 3, rect.height()), colour('primary'))
        badge_width = max(26, QFontMetrics(font(8, True)).horizontalAdvance(str(row['badge']))+14) if row['badge'] else 0
        name_width = rect.width()-20-(badge_width+8 if badge_width else 0)
        text(painter, QRect(rect.x()+11, rect.y()+3, name_width, 23), row['label'], size=10, bold=True)
        text(painter, QRect(rect.x()+11, rect.y()+25, name_width, 16), f"{row['count']} 樣商品", size=8, color='sub')
        if row['badge']:
            badge = QRect(rect.right()-badge_width-8, rect.y()+14, badge_width, 18)
            painter.fillRect(badge, colour('primary'))
            painter.setFont(font(8, True))
            painter.setPen(colour('panel'))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, str(row['badge']))


class QuoteDelegate(BaseDelegate):
    adjust_requested = Signal(int, int)
    remove_requested = Signal(int)

    @staticmethod
    def columns(rect):
        delete = QRect(rect.right()-29, rect.y(), 30, rect.height())
        subtotal = QRect(delete.x()-86, rect.y(), 86, rect.height())
        qty = QRect(subtotal.x()-84, rect.y(), 84, rect.height())
        price = QRect(qty.x()-76, rect.y(), 76, rect.height())
        name = QRect(rect.x()+6, rect.y(), max(1, price.x()-rect.x()-10), rect.height())
        return name, price, qty, subtotal, delete

    @staticmethod
    def controls(rect):
        _, _, qty, _, delete = QuoteDelegate.columns(rect)
        return QRect(qty.x(), rect.y()+10, 24, 24), QRect(qty.x()+54, rect.y()+10, 24, 24), QRect(delete.x()+4, rect.y()+11, 22, 22)

    def sizeHint(self, option, index):
        return QSize(440, 24 if index.data(ROW_ROLE)['kind'] == 'group' else 44)

    def paint_row(self, painter, option, index, row):
        rect = option.rect
        if row['kind'] == 'group':
            self.paint_group(painter, rect, row)
            return
        painter.fillRect(rect, colour('header_bg' if option.state & QStyle.StateFlag.State_MouseOver else 'panel'))
        item = row['item']
        name, price, qty, subtotal, delete = self.columns(rect)
        text(painter, QRect(name.x(), rect.y()+2, name.width(), 22), item.product_name)
        text(painter, QRect(name.x(), rect.y()+25, name.width(), 16), item.group, size=8, color='sub')
        text(painter, price.adjusted(0, 0, -4, 0), f'${item.unit_price:,}', size=10, mono=True, color='sub', right=True)
        text(painter, QRect(qty.x()+25, qty.y(), 28, qty.height()), str(item.qty), bold=True, right=True)
        text(painter, subtotal.adjusted(0, 0, -4, 0), f'${item.subtotal:,}', size=10, bold=True, mono=True, right=True)
        minus, plus, remove = self.controls(rect)
        button(painter, minus, '−')
        button(painter, plus, '+')
        button(painter, remove, '✕')

    def editorEvent(self, event, model, option, index):
        row = index.data(ROW_ROLE)
        if row['kind'] != 'quote':
            return False
        minus, plus, remove = self.controls(option.rect)
        action = self.clicked_control(event, index, {'minus': minus, 'plus': plus, 'remove': remove})
        if action in ('minus', 'plus'):
            self.adjust_requested.emit(row['source_index'], -1 if action == 'minus' else 1)
            return True
        if action == 'remove':
            self.remove_requested.emit(row['source_index'])
            return True
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Delete:
            self.remove_requested.emit(row['source_index'])
            return True
        return False
