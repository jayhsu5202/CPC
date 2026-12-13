<h1 align="center">CPC 專業電腦估價工具</h1>

<p align="center">
  在同一個視窗挑零件　算預算　匯出報價單<br>
  Windows 桌面版　繁體中文介面　免安裝 Python
</p>

<p align="center">
  <a href="https://github.com/jayhsu5202/CPC/releases/latest/download/CPC.exe"><strong>⬇️ 下載 Windows 版</strong></a>　
  <a href="https://github.com/jayhsu5202/CPC/releases/latest">版本資訊與校驗碼</a>　
  <a href="https://github.com/jayhsu5202/CPC/issues">回報問題</a>
</p>

<p align="center">
  <a href="https://github.com/topics/pc-building">#PCBuilding</a>　
  <a href="https://github.com/topics/pc-parts">#PCParts</a>　
  <a href="https://github.com/topics/windows">#Windows</a>　
  <a href="https://github.com/topics/python">#Python</a>　
  <a href="https://github.com/topics/pyside6">#PySide6</a>　
  <a href="https://github.com/topics/qt6">#Qt6</a>
</p>

![CPC 三欄式介面　左側切換零件分類　中間比較商品　右側查看四件零件的報價總額](docs/images/demo-quote.png)

## 🚀 第一次使用

CPC 沒有預設資料來源　請先準備兩個符合下方資料格式的完整網址

1. 將 `CPC.exe` 放在有寫入權限的資料夾並開啟
2. 點選右上角的 **設定來源**　分別貼上商品頁與即時價格網址
3. 按 **儲存並更新**　下次開啟會自動沿用這組設定

| 設定欄位 | 需要的內容 |
| --- | --- |
| 商品頁網址 | 提供零件分類與商品編號的 HTML 頁面 |
| 即時價格網址 | 提供各分類價格陣列的文字回應 |

兩欄都支援 HTTP 與 HTTPS　建議優先使用 HTTPS

> **看得到商品頁卻無法更新價格**
>
> 請先核對第二欄是否誤填成商品頁網址<br>
> 兩個網址可以來自同一個網站　但回傳的內容必須分別符合商品與價格格式

<details>
<summary>🔐 核對下載檔案的 SHA-256</summary>

從同一版 [Releases](https://github.com/jayhsu5202/CPC/releases/latest) 下載 `CPC.exe` 和 `SHA256SUMS.txt`

在下載資料夾開啟 PowerShell　執行下列指令並比對兩行雜湊值

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath '.\CPC.exe').Hash
Get-Content -LiteralPath '.\SHA256SUMS.txt'
```

</details>

## 🧩 從選購到報價

| 依分類比較規格 | 跨分類搜尋型號 |
| --- | --- |
| [![處理器分類與各型號單價](docs/images/demo-cpu-list.png)](docs/images/demo-cpu-list.png) | [![搜尋 NVMe 並勾選兩項商品](docs/images/demo-search.png)](docs/images/demo-search.png) |
| 在左側選取處理器　用分類搜尋縮小範圍 | 在頂端搜尋 `NVMe`　同時查看固態硬碟與外接盒 |

**加入零件**　點商品旁的 `＋` 加入單件　也可以勾選多項商品再按 **加入報價**

**調整預算**　在右側用 `＋` 和 `－` 調整數量　每項小計與報價總額會同步更新

**更新價格**　可手動更新或每 15 分鐘自動更新　已加入報價單的零件保留加入時的單價

**匯出清單**　可選擇當前報價單　單一分類或全部分類　支援 Excel 與 CSV

> 若要保留這次估價　請在關閉程式前匯出報價單<br>
> 截圖中的商品與價格僅供操作示範

## 🛠️ 技術棧

| 技術 | 在 CPC 中的用途 |
| --- | --- |
| Python 3.12 | [商品與報價模型](src/models.py)　數量與金額計算 |
| PySide6 與 Qt 6 | [桌面介面](src/qt/app.py)　三欄式清單與背景更新 |
| Requests | [讀取商品與價格](src/fetch.py)　處理 CP950 編碼 |
| HTMLParser 與 re | [解析資料](src/parse.py)　依分類與商品編號對應價格 |
| openpyxl 與 csv | [匯出報價](src/export.py)　Excel 分類工作表與 UTF-8 BOM 格式的 CSV |
| PyInstaller | 打包成單一 Windows 執行檔 |

## 🔌 資料來源規格

CPC 先讀取商品頁建立清單　再用分類編號與商品編號查找即時價格

兩個來源都使用 `HTTP GET`　回應編碼為 `CP950`　程式只讀取價格陣列並且不執行回應中的腳本

<details>
<summary><strong>查看商品頁與即時價格的最小範例</strong></summary>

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

`n1` 代表分類 1　每件商品的 `value` 在同一分類內必須是唯一的正整數　編號可以跳號

品名後接 `, $` 與整數原價　`optgroup` 可省略　停用項目與說明列僅供顯示

### 即時價格文字

```text
c1 = [0, 3100, 99999]
```

`c1` 對應 `n1`　以商品的 `value` 作為陣列索引　索引從 0 開始

| 商品 | 查價位置 | 結果 |
| --- | --- | --- |
| 示範處理器 A | `c1[1]` | 原價 3200　以即時價 3100 加入報價 |
| 示範處理器 B | `c1[2]` | `99999` 代表無貨　無法加入報價 |

缺價與停售商品也無法加入報價　停售代碼為 `0` 或 `99998`

價格請求會附加 `Duty=1` 與 `ftime`　後者取自商品頁的 `Itime`　找不到時使用目前的 Unix 時間秒數

</details>

### 本機設定與隱私

網址以明文儲存在 `data/settings.json`　下載快取也保存在 `data/`　分享程式時請排除整個資料夾

價格請求會將商品頁網址作為 `Referer` 傳送給價格來源　請使用可信任的來源並避免在網址中放入密碼或權杖

## 🧑‍💻 開發與建置

在 Windows 安裝 Python 3.12 後　從專案根目錄開啟 PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_qt.py
```

<details>
<summary><strong>建置 Windows 單檔版</strong></summary>

沿用上方的虛擬環境　建置完成後可在 `dist/CPC.exe` 找到執行檔

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
$iconPath = (Resolve-Path -LiteralPath freelancer.ico).Path
.\.venv\Scripts\python.exe -m PyInstaller --noupx --onefile --windowed `
  --name CPC --icon $iconPath --add-data "$iconPath;." `
  --exclude-module wx --exclude-module PyQt5 --exclude-module PyQt6 `
  --specpath build --workpath build/work --distpath dist run_qt.py
```

</details>
