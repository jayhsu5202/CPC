"""List data models. Rows refer to exact shared Product/QuoteItem objects."""
from collections import Counter
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Signal

ROW_ROLE = Qt.ItemDataRole.UserRole + 1


class RowsModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.rows):
            return None
        row = self.rows[index.row()]
        if role == ROW_ROLE:
            return row
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            return row['label']
        if role == Qt.ItemDataRole.ToolTipRole:
            return row.get('tooltip', row['label'])
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        row = self.rows[index.row()]
        flags = Qt.ItemFlag.ItemIsEnabled
        if row['kind'] in ('product', 'category', 'quote'):
            flags |= Qt.ItemFlag.ItemIsSelectable
        return flags


class ProductModel(RowsModel):
    checked_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.checked = set()

    def render(self, pairs):
        rows = []
        previous = None
        current_group = None
        for category, product in pairs:
            key = (category.index, product.group)
            if key != previous:
                current_group = None
                if product.group:
                    current_group = dict(kind='group', label=product.group, count=0)
                    rows.append(current_group)
            if current_group is not None and product.orderable:
                current_group['count'] += 1
            previous = key
            rows.append(dict(kind='product' if product.orderable else 'note',
                             category=category, product=product, label=product.name,
                             tooltip=product.raw or product.name))
        self.checked.clear()
        self.replace(rows)
        self.checked_changed.emit()

    def flags(self, index):
        flags = super().flags(index)
        if index.isValid() and self.rows[index.row()]['kind'] == 'product':
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.CheckStateRole and index.isValid():
            if self.rows[index.row()]['kind'] == 'product':
                return Qt.CheckState.Checked if index.row() in self.checked else Qt.CheckState.Unchecked
        return super().data(index, role)

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if role != Qt.ItemDataRole.CheckStateRole or not index.isValid():
            return False
        if self.rows[index.row()]['kind'] != 'product':
            return False
        if value == Qt.CheckState.Checked or value == Qt.CheckState.Checked.value:
            self.checked.add(index.row())
        else:
            self.checked.discard(index.row())
        self.dataChanged.emit(index, index, [Qt.ItemDataRole.CheckStateRole])
        self.checked_changed.emit()
        return True

    def clear_checked(self):
        changed = sorted(self.checked)
        self.checked.clear()
        for row in changed:
            self.dataChanged.emit(self.index(row), self.index(row), [Qt.ItemDataRole.CheckStateRole])
        self.checked_changed.emit()


class CategoryModel(RowsModel):
    def render(self, categories, quote):
        quantities = Counter()
        for item in quote.items:
            quantities[item.category] += item.qty
        self.replace([dict(kind='category', category=c, label=f'{c.index}. {c.name}',
                           count=c.count, badge=quantities[c.name]) for c in categories])

    def update_badges(self, quote):
        quantities = Counter()
        for item in quote.items:
            quantities[item.category] += item.qty
        for i, row in enumerate(self.rows):
            value = quantities[row['category'].name]
            if row['badge'] != value:
                row['badge'] = value
                self.dataChanged.emit(self.index(i), self.index(i), [])


class QuoteModel(RowsModel):
    def render(self, quote):
        rows = []
        # Keep insertion order and exact model index for every action.
        for i, item in enumerate(quote.items):
            key = (item.category, item.group)
            if i == 0 or key != (quote.items[i-1].category, quote.items[i-1].group):
                rows.append(dict(kind='group', label=item.group or '其他', count=0))
            rows.append(dict(kind='quote', item=item, source_index=i, label=item.product_name,
                             tooltip='\n'.join(filter(None, [item.category, item.group, item.raw or item.product_name]))))
        group = None
        for row in rows:
            if row['kind'] == 'group':
                group = row
            else:
                group['count'] += row['item'].qty
        self.replace(rows)

    def refresh_quantities(self):
        group = None
        for row in self.rows:
            if row['kind'] == 'group':
                group = row
                group['count'] = 0
            else:
                group['count'] += row['item'].qty
        if self.rows:
            self.dataChanged.emit(self.index(0), self.index(len(self.rows)-1), [])
