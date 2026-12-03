[English](README.md) | **繁體中文**

# KitchBot Vulcan — 本機藍牙網頁控制器 (Local BLE)

輕量、純靜態的 **Web Bluetooth PWA**，透過藍牙低功耗（BLE）直接在本機控制 **KitchBot Vulcan 智慧溫控器** —— **無需帳號、無需雲端伺服器、免安裝 App**。

- **線上網頁版**：https://tonyshare1.github.io/kitchbot-vulcan-ble/
- **產品介紹影片**：https://www.youtube.com/watch?v=KT8-vZgr5Fg

## 功能特色
- **本機直連 BLE**：直接連線至 Vulcan GATT 服務（`000018AA-0000-1000-8000-00805F9B34FB`）。
- **即時狀態監控**：顯示目前溫度、目標溫度、運作狀態（`已關機`、`休眠中`、`加熱中`、`保溫中`、`已完成／持續保溫`、`全功率`、`感測線錯誤 F005`）、已烹調／剩餘時間、韌體版本與 Wi-Fi MAC。
- **電源與模式控制**：開機、休眠（停止）、全功率、關機。
- **快速定溫與 5 段排程**：可設定單一溫度（`0.1 – 350.0 °C`）或最多 5 段「溫度＋時間」排程，直接寫入 Vulcan 硬體獨立執行。
- **本機常用預設**：使用瀏覽器 `localStorage` 儲存並一鍵載入個人常用食譜排程。
- **多語系介面**：內建 **繁體中文（`zh-TW`）** 與 **English（`en`）** 即時切換。
- **離線 PWA 支援**：透過 Service Worker（`sw.js`）快取，開啟一次後即使離線也能使用。
- **模擬模式（Demo）**：未連接硬體時也能預覽完整介面與操作流程。

## 瀏覽器支援度
| 平台 | 瀏覽器 | 支援狀態 |
|---|---|---|
| Android | Chrome / Edge | 支援（可「加入主畫面」作為 PWA 使用） |
| Windows / macOS / Linux | Chrome / Edge | 支援 |
| iOS | Safari / Chrome | 不支援（Apple 限制 WebKit 未實作 Web Bluetooth；可改用 [Bluefy](https://apps.apple.com/app/bluefy-web-ble-browser/id1492822055) 開啟網址） |

> Web Bluetooth 需要在 **HTTPS**（GitHub Pages、Cloudflare Pages、Netlify 皆自動提供）或 `http://localhost` 環境下執行。

## 部署到 GitHub Pages
1. 將本專案檔案推送至 GitHub 儲存庫。
2. 開啟 **Settings → Pages**。
3. 在 **Build and deployment** 中選擇 **Deploy from a branch**，分支選 `main`、資料夾選 `/ (root)` 並按 **Save**。
4. 使用 Chrome 或 Edge 開啟 `https://<your-username>.github.io/<your-repo>/`。

## BLE 通訊協定摘要
- **主要服務（Service）**：`000018AA-0000-1000-8000-00805F9B34FB`
- **`00001AAA`（Read / Notify）**：38 位元組 ASCII 狀態字串（`status`、`sub_status`、`溫度×10`、`目標溫度×10`、旗標、`tick`、`token`、韌體版本、`tick2`）與即時通知（`0x01` 狀態變更、`0x02` 目前溫度、`0x03` 目標溫度）。
- **`00001AAB`（Write / Read SSID）**：電源控制指令 `[0x80, 0x01, cmd]`（`0x00` 休眠停止、`0x01` 開機啟動、`0x02` 全功率、`0x03` 關機）。
- **`00001AAC`（Read / Write）**：20 位元組排程資料（5 段 × little-endian `uint16(溫度 × 10)` + `uint16(分鐘數)`）。每個有效步驟的溫度必須 **`≥ 0.1 °C`**。
- **`00001AAD`（Read）**：Wi-Fi MAC 位址（12 字元 ASCII 十六進位）。

### 硬體實測注意事項
- **計時邏輯**：倒數計時在探針**首次達到目標溫度後**才開始（`tick2 > 0`）。全部排程時間結束後，Vulcan 會進入 `0002/0003`（**已完成／持續保溫**），而不會自動斷電。
- **離線自動停止加熱技巧**：若希望在計時結束後不連藍牙也能自動停止加熱，可在最後多加一段低於室溫的非零溫度步驟（例如：`10.0 °C`、1 分鐘）。

## AI Agent 無介面 Skill 與 Python CLI
想讓 AI Agent 或腳本不透過前端介面、直接以 BLE 控制 Vulcan：
- Skill 說明與完整 GATT 協定：[`skills/kitchbot-vulcan-ble/SKILL.md`](skills/kitchbot-vulcan-ble/SKILL.md)
- Python（`bleak`）命令列工具（支援 `--json`）：[`skills/kitchbot-vulcan-ble/scripts/vulcan_ble.py`](skills/kitchbot-vulcan-ble/scripts/vulcan_ble.py)
