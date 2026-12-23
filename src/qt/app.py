"""Qt frontend preserving the existing three-column quote workflow."""
from copy import deepcopy
from pathlib import Path
import sys

from PySide6.QtCore import QSettings, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QIcon, QPainter, QPalette
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget)
from PySide6.QtWidgets import QDialog
from src import config, export, fetch, parse
from src.config import APP_VERSION
from src.models import Quote
from .list_models import CategoryModel, ProductModel, QuoteModel, ROW_ROLE
from .theme import STYLE, colour, font
from .views import CategoryDelegate, ProductDelegate, ProductListView, QuoteDelegate, SmoothListView, text

QT_VERSION = APP_VERSION + '-qt.1'


class ElideLabel(QLabel):
    def __init__(self, value='', parent=None):
        super().__init__(value, parent)
        self.setMinimumWidth(0)

    def setText(self, value):
        super().setText(value)
        self.setToolTip(value)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.drawText(self.contentsRect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.contentsRect().width()))


class SearchEdit(QLineEdit):
    def __init__(self, hint):
        super().__init__()
        self.setPlaceholderText(hint)
        self.setClearButtonEnabled(True)
        self.setFixedHeight(32)
        self.setMinimumWidth(140)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.clear()
            return
        super().keyPressEvent(event)


class QuoteHeader(QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setFixedHeight(24)
        view.verticalScrollBar().rangeChanged.connect(lambda *_: self.update())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), colour('group_bg'))
        rect = self.rect().adjusted(0, 0, -self.view.verticalScrollBar().width() if self.view.verticalScrollBar().isVisible() else 0, 0)
        name, price, qty, subtotal, _ = QuoteDelegate.columns(rect)
        text(painter, name, '品名 / 規格', size=8, color='sub')
        for target, value in ((price, '單價'), (qty, '數量'), (subtotal, '小計')):
            text(painter, target.adjusted(0, 0, -4, 0), value, size=8, color='sub', right=True)


class Job(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, operation, parent):
        super().__init__(parent)
        self.operation = operation

    def run(self):
        try:
            result = self.operation(self)
            if not self.isInterruptionRequested():
                self.succeeded.emit(result)
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.failed.emit(str(exc))


def box(name='panel', horizontal=False, margins=(0, 0, 0, 0), spacing=0):
    panel = QFrame()
    panel.setObjectName(name)
    layout = QHBoxLayout(panel) if horizontal else QVBoxLayout(panel)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return panel, layout


def push(label, callback, kind=None):
    result = QPushButton(label)
    if kind:
        result.setProperty('kind', kind)
    result.clicked.connect(callback)
    result.setCursor(Qt.CursorShape.PointingHandCursor)
    return result


class SourceDialog(QDialog):
    def __init__(self, parent, urls):
        super().__init__(parent)
        self.setWindowTitle('網址設定')
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(8)
        title = QLabel('資料來源')
        title.setFont(font(12, True))
        layout.addWidget(title)
        hint = QLabel('請填入相容的資料網址。設定只會儲存在這台電腦。')
        hint.setStyleSheet('color: ' + colour('sub').name())
        layout.addWidget(hint)
        self.fields = []
        for label, value in zip(('商品頁網址', '即時價格網址'), urls):
            layout.addSpacing(4)
            field = QLineEdit(value)
            field.setAccessibleName(label)
            field.setPlaceholderText('貼上完整的 HTTP 或 HTTPS 網址')
            field.setClearButtonEnabled(True)
            layout.addWidget(QLabel(label))
            layout.addWidget(field)
            self.fields.append(field)
        self.error = QLabel()
        self.error.setStyleSheet('color: ' + colour('danger').name())
        layout.addWidget(self.error)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(push('取消', self.reject))
        save = push('儲存並更新', self.accept, 'primary')
        save.setDefault(True)
        actions.addWidget(save)
        layout.addLayout(actions)

    def accept(self):
        self.urls = tuple(field.text().strip() for field in self.fields)
        for field, url in zip(self.fields, self.urls):
            if not config.valid_url(url):
                self.error.setText('請填寫有效的' + field.accessibleName())
                field.setFocus()
                return
        try:
            config.save_urls(*self.urls)
        except OSError:
            self.error.setText('無法儲存設定，請確認資料夾寫入權限。')
            return
        super().accept()


class MainWindow(QMainWindow):
    AUTO_INTERVAL_MS = 900000

    def __init__(self, autoload=True):
        super().__init__()
        self.setWindowTitle(f'{config.APP_NAME} v{QT_VERSION}')
        self.urls = config.read_urls()
        self.resize(1600, 940)
        self.setMinimumSize(1200, 720)
        base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
        self.setWindowIcon(QIcon(str(base / 'freelancer.ico')))
        self.categories = []
        self.current_cat = None
        self.quote = Quote()
        self.data_revision = 0
        self.jobs = {}
        self.closing = False
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(200)
        self.search_timer.timeout.connect(self.render_products)
        self.auto_timer = QTimer(self)
        self.auto_timer.setSingleShot(True)
        self.auto_timer.setInterval(self.AUTO_INTERVAL_MS)
        self.auto_timer.timeout.connect(self.load)
        self.flash_timer = QTimer(self)
        self.flash_timer.setSingleShot(True)
        self.flash_timer.timeout.connect(lambda: self.status.hide())
        self._build()
        if not all(map(config.valid_url, self.urls)):
            self.update_button.setText('設定來源')
            self.auto_check.setEnabled(False)
            self.product_view.empty_message = '尚未設定資料來源\n點選上方「設定來源」即可開始'
        elif autoload:
            QTimer.singleShot(0, self.load)

    def _build(self):
        root = QWidget()
        root.setObjectName('root')
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.toolbar, header = box('toolbar', True, (14, 8, 12, 8), 6)
        self.toolbar.setFixedHeight(52)
        title = QLabel(config.APP_NAME)
        title.setFont(font(12, True))
        header.addWidget(title)
        self.global_search = SearchEdit('全域搜尋所有零件（輸入型號…）')
        self.global_search.setMinimumWidth(160)
        header.addWidget(self.global_search, 1)
        self.full_export = push('📤 匯出全部完整報價', lambda: self.export_data('full'))
        self.quote_export = push('📄 匯出報價單', lambda: self.export_data('quote'), 'primary')
        self.update_button = push('⟳ 更新資料', self.load, 'success')
        self.auto_check = QCheckBox('自動更新(15分)')
        self.preferences = QSettings(str(config.DATA_DIR / 'preferences.ini'), QSettings.Format.IniFormat)
        saved = self.preferences.value('auto', True)
        self.auto_check.setChecked(str(saved).strip().lower() not in ('false', '0', 'no', 'off'))
        self.auto_check.toggled.connect(self.toggle_auto)
        self.settings_button = push('設定', self.configure)
        self.settings_button.setToolTip('設定商品頁與即時價格網址')
        for widget in (self.full_export, self.quote_export, self.update_button, self.auto_check, self.settings_button):
            header.addWidget(widget)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setFixedSize(36, 6)
        self.progress.hide()
        header.addWidget(self.progress)
        self.status = ElideLabel()
        self.status.setFixedWidth(140)
        self.status.setFont(font(8))
        self.status.hide()
        header.addWidget(self.status)
        outer.addWidget(self.toolbar)
        body, row = box('root', True, (8, 8, 8, 8), 8)
        outer.addWidget(body, 1)

        sidebar, left = box()
        sidebar.setFixedWidth(232)
        catbar, catlayout = box('bar', True, (10, 0, 8, 0))
        catbar.setFixedHeight(32)
        catlayout.addWidget(QLabel('零件分類'))
        left.addWidget(catbar)
        self.category_model = CategoryModel(self)
        self.category_view = SmoothListView()
        self.category_view.setModel(self.category_model)
        self.category_view.setItemDelegate(CategoryDelegate(self.category_view))
        self.category_view.clicked.connect(lambda index: self.select_category(index.data(ROW_ROLE)['category']))
        self.category_view.activated.connect(lambda index: self.select_category(index.data(ROW_ROLE)['category']))
        left.addWidget(self.category_view, 1)
        row.addWidget(sidebar)

        products, middle = box()
        productbar, productlayout = box('bar', True, (8, 2, 8, 2), 4)
        productbar.setFixedHeight(32)
        self.product_title = ElideLabel('請先載入資料')
        self.product_title.setFont(font(10, True))
        self.product_title.setMinimumWidth(80)
        productlayout.addWidget(self.product_title, 1)
        self.local_search = SearchEdit('搜尋當前分類…')
        self.local_search.setFixedSize(200, 28)
        productlayout.addWidget(self.local_search)
        self.current_export = push('📤 匯出', lambda: self.export_data('current'))
        self.current_export.setFixedWidth(80)
        productlayout.addWidget(self.current_export)
        middle.addWidget(productbar)
        self.summary = ElideLabel()
        self.summary.setFixedHeight(20)
        self.summary.setContentsMargins(8, 0, 8, 0)
        self.summary.setFont(font(8))
        middle.addWidget(self.summary)
        self.product_model = ProductModel(self)
        self.product_view = ProductListView()
        self.product_view.empty_message = '尚無商品\n（請先載入資料，或換個搜尋關鍵字）'
        self.product_view.setModel(self.product_model)
        self.product_delegate = ProductDelegate(self.product_view)
        self.product_view.setItemDelegate(self.product_delegate)
        self.product_delegate.add_requested.connect(self.add_quote)
        middle.addWidget(self.product_view, 1)
        foot, footlayout = box('bar', True, (8, 2, 8, 2))
        self.batch_add = push('＋ 加入報價（可多選）', self.add_checked, 'primary')
        footlayout.addWidget(self.batch_add)
        footlayout.addStretch()
        middle.addWidget(foot)
        row.addWidget(products, 1)

        cart, right = box()
        cart.setFixedWidth(480)
        cartbar, cartlayout = box('bar', True, (12, 0, 12, 0))
        cartbar.setFixedHeight(26)
        carttitle = QLabel('📋 當前報價單')
        carttitle.setFont(font(11, True))
        cartlayout.addWidget(carttitle)
        cartlayout.addStretch()
        self.cart_count = QLabel('共 0 件')
        self.cart_count.setFont(font(8))
        cartlayout.addWidget(self.cart_count)
        right.addWidget(cartbar)
        self.quote_model = QuoteModel(self)
        self.quote_view = SmoothListView()
        self.quote_view.empty_message = '尚未加入任何零件\n（左側點「＋」或雙擊商品）'
        self.quote_view.setModel(self.quote_model)
        self.quote_delegate = QuoteDelegate(self.quote_view)
        self.quote_view.setItemDelegate(self.quote_delegate)
        self.quote_delegate.adjust_requested.connect(self.adjust_qty)
        self.quote_delegate.remove_requested.connect(self.remove_item)
        right.addWidget(QuoteHeader(self.quote_view))
        right.addWidget(self.quote_view, 1)
        cartfoot, cartfootlayout = box('bar', False, (12, 6, 12, 6), 6)
        totals = QHBoxLayout()
        totals.addWidget(QLabel('報價總額：'))
        self.total_label = QLabel('$ 0')
        self.total_label.setFont(font(15, True, True))
        self.total_label.setStyleSheet('color: ' + colour('danger').name())
        totals.addWidget(self.total_label)
        totals.addStretch()
        cartfootlayout.addLayout(totals)
        actions = QHBoxLayout()
        self.clear_button = push('🗑 清空全部', self.clear_quote, 'danger')
        self.bottom_export = push('📄 匯出報價單', lambda: self.export_data('quote'), 'primary')
        actions.addWidget(self.clear_button)
        actions.addStretch()
        actions.addWidget(self.bottom_export)
        cartfootlayout.addLayout(actions)
        right.addWidget(cartfoot)
        row.addWidget(cart)
        self.setCentralWidget(root)
        self.global_search.textChanged.connect(self.schedule_search)
        self.local_search.textChanged.connect(self.schedule_search)
        self.setTabOrder(self.global_search, self.category_view)
        self.setTabOrder(self.category_view, self.local_search)
        self.setTabOrder(self.local_search, self.product_view)
        self.setTabOrder(self.product_view, self.batch_add)
        self.setTabOrder(self.batch_add, self.quote_view)

    def schedule_search(self):
        self.search_timer.start()

    def select_category(self, category):
        self.search_timer.stop()
        self.current_cat = category
        for search in (self.global_search, self.local_search):
            search.blockSignals(True)
            search.clear()
            search.blockSignals(False)
        for i, row in enumerate(self.category_model.rows):
            if row['category'].index == category.index:
                self.category_view.setCurrentIndex(self.category_model.index(i))
                break
        self.render_products()

    def render_products(self):
        self.search_timer.stop()
        global_query = self.global_search.text().strip().casefold()
        local_query = self.local_search.text().strip().casefold()
        if global_query:
            pairs = [(c, p) for c in self.categories for p in c.products
                     if global_query in (p.name + ' ' + p.group + ' ' + p.raw).casefold()]
            self.product_title.setText(f'全域搜尋：{global_query}（{len(pairs)}）')
        else:
            pairs = [(self.current_cat, p) for p in self.current_cat.products] if self.current_cat else []
            if local_query:
                pairs = [(c, p) for c, p in pairs if local_query in (p.name + ' ' + p.group).casefold()]
            self.product_title.setText(self.current_cat.name if self.current_cat else '請先載入資料')
        self.product_view.stop_scroll()
        self.product_model.render(pairs)
        self.product_view.scrollToTop()
        goods = sum(p.orderable for _, p in pairs)
        hot = sum(p.orderable and p.status == '熱賣' for _, p in pairs)
        self.summary.setText(f'共有商品 {goods} 樣，熱賣 {hot}')

    def _add_product(self, category, product):
        if not product.orderable or product.price <= 0 or product.price in (99998, 99999):
            return
        self.quote.add(category.name, product.name, product.price, group=product.group,
                       status=product.status, raw=product.raw,
                       source_id=(self.data_revision, category.index, product.value))

    def add_quote(self, category, product):
        self._add_product(category, product)
        self.refresh_quote()

    def add_checked(self):
        for i in sorted(self.product_model.checked):
            row = self.product_model.rows[i]
            self._add_product(row['category'], row['product'])
        self.product_model.clear_checked()
        self.refresh_quote()

    def refresh_quote(self):
        position = self.quote_view.verticalScrollBar().value()
        self.quote_view.stop_scroll()
        self.quote_model.render(self.quote)
        self.quote_view.verticalScrollBar().setValue(position)
        self.refresh_totals()

    def refresh_totals(self):
        self.total_label.setText(f'$ {self.quote.total():,}')
        self.cart_count.setText(f'共 {self.quote.total_count()} 件')
        self.category_model.update_badges(self.quote)

    def adjust_qty(self, index, delta):
        self.quote.adjust_qty(index, delta)
        self.quote_model.refresh_quantities()
        self.refresh_totals()

    def remove_item(self, index):
        self.quote.remove(index)
        self.refresh_quote()

    def clear_quote(self):
        if not self.quote.items:
            return
        if QMessageBox.question(self, '確認', '確定要清空「所有」報價單項目嗎？',
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.quote.clear()
            self.refresh_quote()

    def set_status(self, value, busy=False, error=False):
        self.flash_timer.stop()
        self.status.setText(value)
        self.status.show()
        self.status.setStyleSheet('color: ' + colour('danger' if error else 'primary' if busy else 'success').name())
        self.progress.setVisible(busy)
        if not busy and not error:
            self.flash_timer.start(4000)

    def start_job(self, key, operation, success, failure):
        if key in self.jobs:
            return False
        job = Job(operation, self)
        job.setObjectName(key)
        self.jobs[key] = job
        job.succeeded.connect(success)
        job.failed.connect(failure)
        job.progress.connect(self.job_progress)
        job.finished.connect(self.job_finished)
        job.start()
        return True

    @Slot(str)
    def job_progress(self, message):
        if not self.closing:
            self.set_status(message, busy=True)

    @Slot()
    def job_finished(self):
        job = self.sender()
        key = job.objectName()
        self.jobs.pop(key, None)
        job.deleteLater()
        if self.closing and not self.jobs:
            self.close()

    def configure(self):
        if self.closing or self.jobs:
            return
        self.auto_timer.stop()
        dialog = SourceDialog(self, self.urls)
        accepted = dialog.exec()
        dialog.deleteLater()
        if not accepted:
            self.schedule_auto()
            return
        if self.urls != dialog.urls:
            self.categories = []
            self.current_cat = None
            self.category_model.render([], self.quote)
            self.render_products()
        self.urls = dialog.urls
        self.auto_check.setEnabled(True)
        self.product_view.empty_message = '尚無商品\n請更新資料或換個搜尋關鍵字'
        self.load()

    def load(self):
        if self.closing or self.jobs:
            return
        if not all(map(config.valid_url, self.urls)):
            self.configure()
            return
        self.auto_timer.stop()
        self.set_exports_enabled(False)
        self.update_button.setText('⌛ 抓取中…')
        self.set_status('正在讀取商品…', busy=True)
        urls = self.urls
        self.start_job('load', lambda job: self.fetch_data(job, *urls), self.after_load, self.load_error)

    @staticmethod
    def fetch_data(job, catalog, prices):
        html = fetch.fetch_catalog(catalog)
        if job.isInterruptionRequested():
            return None
        job.progress.emit('正在抓取即時價格…')
        ajax = fetch.fetch_prices(prices, catalog, html)
        if job.isInterruptionRequested():
            return None
        job.progress.emit('正在核對與整理資料…')
        return parse.parse_categories(html, ajax)

    @Slot(object)
    def after_load(self, categories):
        if self.closing:
            return
        self.categories = categories
        self.data_revision += 1
        self.category_model.render(categories, self.quote)
        self.current_cat = categories[0] if categories else None
        if self.current_cat:
            self.select_category(self.current_cat)
        else:
            self.render_products()
        self.set_exports_enabled(True)
        self.update_button.setText('⟳ 更新資料')
        self.set_status('資料已更新')
        self.schedule_auto()

    @Slot(str)
    def load_error(self, error):
        if self.closing:
            return
        self.set_exports_enabled(True)
        self.update_button.setText('⟳ 更新資料')
        self.set_status('資料抓取失敗：' + error, error=True)
        self.schedule_auto()

    def toggle_auto(self, enabled):
        self.preferences.setValue('auto', enabled)
        self.preferences.sync()
        if self.preferences.status() != QSettings.Status.NoError:
            self.set_status('無法儲存自動更新設定', error=True)
        self.auto_timer.stop()
        if enabled and 'load' not in self.jobs:
            self.schedule_auto()

    def schedule_auto(self):
        if self.auto_check.isChecked() and not self.closing:
            self.auto_timer.start(self.AUTO_INTERVAL_MS)

    def export_data(self, kind):
        if self.closing or self.jobs:
            return
        data = self.quote if kind == 'quote' else ([self.current_cat] if kind == 'current' and self.current_cat else self.categories if kind == 'full' else [])
        if not (self.quote.items if kind == 'quote' else data):
            QMessageBox.information(self, '匯出', '報價單是空的' if kind == 'quote' else '尚無資料')
            return
        label = '報價單' if kind == 'quote' else f'分類{self.current_cat.index}' if kind == 'current' else '完整分類報價'
        initial = f'{config.APP_NAME}_{label}.xlsx'
        self.auto_timer.stop()
        path, selected = QFileDialog.getSaveFileName(self, '請選擇要儲存的檔案', initial, 'Excel (*.xlsx);;CSV (*.csv)')
        if not path:
            self.schedule_auto()
            return
        if self.closing or self.jobs:
            return
        if not Path(path).suffix:
            path += '.csv' if 'CSV' in selected else '.xlsx'
        snapshot = deepcopy(data)
        extension = 'csv' if path.lower().endswith('.csv') else 'xlsx'
        operation = getattr(export, ('export_quote_' if kind == 'quote' else 'export_categories_') + extension)
        self.set_exports_enabled(False)
        self.set_status('正在匯出…', busy=True)
        self.start_job('export', lambda job: operation(snapshot, path), self.export_done, self.export_error)

    def set_exports_enabled(self, enabled):
        for widget in (self.full_export, self.quote_export, self.current_export, self.bottom_export, self.update_button, self.settings_button):
            widget.setEnabled(enabled)

    @Slot(object)
    def export_done(self, path):
        if not self.closing:
            self.set_exports_enabled(True)
            self.set_status('已匯出：' + str(path))
            self.schedule_auto()

    @Slot(str)
    def export_error(self, error):
        if not self.closing:
            self.set_exports_enabled(True)
            self.set_status('匯出失敗：' + error, error=True)
            self.schedule_auto()

    def closeEvent(self, event):
        self.closing = True
        self.auto_timer.stop()
        self.search_timer.stop()
        self.flash_timer.stop()
        if self.jobs:
            for job in self.jobs.values():
                job.requestInterruption()
            self.hide()
            event.ignore()
        else:
            event.accept()


def create_application():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setFont(font())
    palette = QPalette()
    for role, key in ((QPalette.ColorRole.Window, 'panel'), (QPalette.ColorRole.WindowText, 'text'),
                      (QPalette.ColorRole.Base, 'panel'), (QPalette.ColorRole.Text, 'text'),
                      (QPalette.ColorRole.Button, 'panel'), (QPalette.ColorRole.ButtonText, 'text'),
                      (QPalette.ColorRole.Highlight, 'active'), (QPalette.ColorRole.HighlightedText, 'text')):
        palette.setColor(role, colour(key))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    return app


def main():
    app = create_application()
    window = MainWindow()
    window.show()
    frame = window.frameGeometry()
    frame.moveCenter(window.screen().availableGeometry().center())
    window.move(frame.topLeft())
    return app.exec()
