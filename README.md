# CPC 專業電腦估價工具

CPC 是一款 Windows 桌面工具，讓你在同一個視窗挑選電腦零件、查看總價，並將報價單匯出為 Excel 或 CSV。程式沒有預設資料來源，首次使用時請自行填入符合下方格式的兩個網址。

[下載 Windows 執行檔與 SHA-256 校驗碼](https://github.com/jayhsu5202/CPC/releases/latest) · [啟動與設定](#啟動與設定) · [相容資料格式](#相容資料格式)

## 操作示範

### 依分類挑選零件

從左側選擇「處理器 CPU」，在中間比較規格與價格。點商品旁的「＋」，就能將零件加入右側報價單。

![處理器分類中的型號、規格與單價](docs/images/demo-cpu-list.png)

### 跨分類搜尋與多選

在頂端輸入 `NVMe`，可同時找到固態硬碟、外接盒等商品。勾選需要的項目，再按下方的「加入報價（可多選）」。

![全域搜尋 NVMe，勾選兩項商品準備加入報價](docs/images/demo-search.png)

### 調整數量與匯出報價單

切換分類時，右側會保留已選零件。用「＋」「－」調整數量，小計和總額會同步更新。確認後按「匯出報價單」即可存檔。

![四件商品的單價、數量、小計和報價總額](docs/images/demo-quote.png)

截圖中的商品與價格是擷取當下的來源資料，僅用於操作示範，之後可能變動；實際使用的資料來源由使用者自行設定。

## 啟動與設定

- **Windows 執行檔**　將 `CPC電腦估價.exe` 放在可寫入的資料夾，雙擊啟動即可，無須安裝 Python。
- **從原始碼啟動**　安裝 Python 3.12，於本資料夾執行 `python -m pip install -r requirements.txt`，再雙擊 `run_qt.bat` 或執行 `python run_qt.py`。

首次啟動時，點「設定來源」，分別填入「商品頁網址」和「即時價格網址」。前者提供商品清單，後者提供價格陣列。兩欄皆必填，請填寫完整的 HTTP 或 HTTPS 網址。

按「儲存並更新」後，下次啟動會沿用這組網址。日後可從工具列的「設定」修改。

未設定完整時，程式不會連線。勾選自動更新後，每 15 分鐘更新一次。已加入報價單的商品保留加入時的單價。

設定以明文存於程式目錄下的 `data/settings.json`。`data/` 也存放下載快取，已由 Git 忽略。打包或分享資料夾時請排除整個 `data/`。價格請求會以商品頁網址作為 `Referer`，請使用可信任的來源，避免在網址中加入私密資訊。

## 相容資料格式

兩個接點均使用 HTTP GET，回應採 CP950（Big5 擴充）編碼。資料提供者可依下列格式準備回應。

### 商品頁 HTML

```html
<input type=hidden name=Itime value='1234567890'>
<table><tr><td class=w>1<td class=t>處理器</tr></table>
<select name="n1">
  <option value="0">請選擇</option>
  <optgroup label="示範系列">
    <option value="1">示範處理器 A, $3200</option>
    <option value="2">示範處理器 B, $4500</option>
  </optgroup>
</select>
```

`n1` 表示分類 1。每個分類內的商品 `value` 須為唯一正整數，可跳號。品名後接 `, $` 與整數原價。`optgroup` 可省略。停用項目與純說明列只能顯示。

### 即時價格文字

```text
c1 = [0, 3100, 99999]
```

程式會附加 `Duty=1` 與 `ftime` 查詢參數。`ftime` 取自商品頁的 `Itime` 值，找不到時使用目前的 Unix 秒數。

`c1` 對應分類 1。陣列從 0 開始，以商品 `value` 取價。範例中 A 以 3100 元加入報價，B 顯示無貨。缺價、0、99998（停售）與 99999（無貨）均不可加入。程式只解析數字陣列，不執行回應中的腳本。

分類、商品和報價單的欄位定義見 `src/models.py`，完整解析規則見 `src/parse.py`。

## 自行建置 Windows 執行檔

安裝 Python 3.12 後，在專案根目錄開啟 PowerShell，執行下列指令。

```powershell
python -m pip install -r requirements.txt pyinstaller==6.22.3
$iconPath = (Resolve-Path -LiteralPath freelancer.ico).Path
python -m PyInstaller --noupx --onefile --windowed --name 'CPC電腦估價' --icon $iconPath --add-data "$iconPath;." --exclude-module wx --exclude-module PyQt5 --exclude-module PyQt6 --specpath build --workpath build/work --distpath dist run_qt.py
```

建置完成後，執行檔位於 `dist/CPC電腦估價.exe`。若要核對從 Releases 下載的檔案，在下載目錄執行 `Get-FileHash -Algorithm SHA256 -LiteralPath '.\CPC電腦估價.exe'`，比對同一版 `SHA256SUMS.txt` 中的雜湊值。
