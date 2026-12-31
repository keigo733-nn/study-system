# 白紙六法：自動題庫

這個專案每 6 小時自動執行一次，做三件事：

1. 照考選部官方的「考畢試題連結網址」清單，下載試題和答案 PDF。
2. 拆成一題一題、對上答案（有更正答案就用更正版）、標出題目裡的法條。
3. 檢查沒問題的試卷才上架到題庫網站，讀書系統打開時會自動抓。

**答案怎麼確認是對的？** 每份試卷上架前，程式會確認答案檔和試題是同一份：年度要相同、試題代號要對得上（答案檔沒印代號時改比科目名稱）、題號要一一對上、答案字母不能超出選項。對不上就不上架。讀書系統裡每題答完都有「試題 PDF／答案 PDF」連結，可以直接對照考選部原檔。

第一次要把 101 年以來約 3.8 萬份試卷全部抓完，為了不造成考選部網站負擔，每次下載間隔 1 秒，**大約需要 2～3 天**。之後只會抓新公布的試卷，幾秒鐘就跑完。

---

## 一次性設定（約 10 分鐘）

### 1. 註冊 GitHub 帳號
到 https://github.com 免費註冊。

### 2. 建立專案
登入後按右上角 **＋ → New repository**：
- Repository name：`study-system`
- 選 **Public**（公開專案才能免費使用自動排程和網站）
- 按 **Create repository**

### 3. 上傳檔案
在新專案頁面按 **uploading an existing file**，把這個資料夾裡的下列項目**整個拖進去**：
`tools`、`data`、`laws`、`docs`、`README.md`
等上傳完成後，按下方的 **Commit changes**。

### 4. 建立自動排程檔
資料夾名稱開頭有「.」的檔案，網頁上傳常常會被略過，所以這個檔案用手動建立：
1. 在專案首頁按 **Add file → Create new file**
2. 檔名欄位輸入：`.github/workflows/update-exams.yml`（打到 `/` 時會自動變成資料夾，這是正常的）
3. 用記事本打開這個資料夾裡的 `設定用/update-exams.yml`，全部複製，貼到大的輸入框
4. 按 **Commit changes**

### 5. 開啟網站（GitHub Pages）
**Settings → Pages**：
- Source 選 **Deploy from a branch**
- Branch 選 **main**，資料夾選 **/docs**，按 **Save**

幾分鐘後，網站就會出現在：`https://你的帳號.github.io/study-system/`
（這就是線上版的讀書系統，手機也能開。）

### 6. 第一次手動執行
**Actions** 分頁 → 如果出現提示，先按綠色按鈕啟用 → 左邊點 **更新考古題題庫** → 右邊 **Run workflow**。
之後每 6 小時會自動執行，不用再管它。

### 7. 讓電腦上的讀書系統連到題庫
打開你電腦上的 `白紙六法.html` → **設定** → **題庫網址** 填：
`https://你的帳號.github.io/study-system/exams/`
按儲存。（用線上版的話不用填，會自動連。）

---

## 試卷清單會自動更新
每次排程都會先看考選部的「考畢試題查詢平臺」（https://wwwq.moex.gov.tw/exam/wFrmExamQandASearch.aspx）有沒有新的考試，
每天再把最近的考試重看一遍，補上更正答案。不用設定。讀不到、或筆數對不起來，就沿用原本那一份；
連續 21 天都沒有成功，那次執行會顯示失敗，GitHub 會寄信通知。

有整份清單的下載連結（政府資料開放平臺 https://data.gov.tw/dataset/170565 ）想優先用它：專案的
**Settings → Secrets and variables → Actions → Variables → New repository variable**，Name 填 `CSV_URL`，Value 貼上連結。
（目前放那份檔案的主機，GitHub 連不進去，所以平常不用它。）

---

## 法規自動更新
另一個排程 `.github/workflows/update-laws.yml` 每週一凌晨從全國法規資料庫下載最新的法律資料，放到 `docs/laws/`。
讀書系統有連網路時會自己去比對：
- 有修正的法規自動換成新條文（沒網路時用檔案內建的版本）
- 筆記裡引用的條文如果文字被修改，引用處會出現 ⚠，提醒你回頭檢查筆記
- 法條頁會列出「最近修正的法規」

設定方式跟考古題排程一樣：**Add file → Create new file**，檔名輸入 `.github/workflows/update-laws.yml`，內容貼上 `設定用/update-laws.yml`，按 Commit changes。然後到 Actions 手動執行一次 **更新法規**。

### 法規更新失敗時
如果 Actions 顯示「下載不到法規資料」，代表法務部網站擋住了 GitHub 的伺服器。備案：
1. 自己用瀏覽器打開 https://law.moj.gov.tw/api/ch/law/json ，會下載一個 zip
2. 把檔名改成 `ChLaw.zip`，上傳到專案的 `data/` 資料夾
3. 再執行一次 **更新法規**（之後每次要更新，就重複這幾步）

---

## 看執行結果
- **Actions** 分頁：每次執行的紀錄，綠色勾勾表示成功。
- `docs/exams/report.md`：本次成功幾份、失敗幾份、失敗原因。
- 失敗的試卷（例如年代較久的掃描檔）不會上架。把 `report.md` 給 Claude 看，修好解析程式後再重跑。
- 加了新的檢查時，已上架的試卷會在沒有新試卷要抓的空檔慢慢重新檢查；沒通過的會自動下架，列在 `report.md` 的「重新檢查後下架」。

## 「考過幾次」怎麼算
每一條法條的次數＝**明文**（題目或選項寫出「第幾條」）＋**推定**（題目沒寫條號，但題幹加上正確答案的文字跟這一條很像）。
推定用 3,000 題有寫條號的題目驗證過，估計正確率約九成以上；只考觀念、沒有引用條文文字的題目不會算進來，所以實際考到的次數只會更多。
法條頁的目錄會用顏色深淺標出各章節的考試熱度。

## 法條頁的其他功能
- **新修法 × 常考**：法務部資料裡的「沿革」記錄每次修法改了哪幾條（`build_laws.py` 會解析），跟考過幾次對照，列出近兩年修正又常考的條文。
- **我的缺漏**：目錄可以切換成「我的缺漏」，標出常考但你還沒做過、或做錯過的條文和章節。
- **白紙默寫**：條文頁、章節頁按「白紙默寫」，期間、數字、得／應／不得會挖空，點一下看答案。
- **依章節刷題**：點進目錄的某一章，可以一次練這一章考過的所有題目。

## 列印
「列印」頁可以印出（每頁有頁碼，一律黑白友善，跟畫面選的風格無關）：
- **考前筆記**：把你收的考點、題目筆記、錯過的條文依法典順序整理成一本，附錯題、整理筆記和「常考但還沒碰過」的提醒。考前一天印這本。
- **法典・考試熱度版**：整部法或某一章，每條標出考過幾次、近兩年修正，附上你的筆記。
- **默寫卷**：條文的期間、數字、得／應挖空，最後附解答。
- **錯題卷**：錯題本印成考卷，最後附答案和你的筆記。
- 康乃爾筆記、背誦卡、法條整理表（依你的整理筆記）。

## 選用：只收法律科目
在 `.github/workflows/update-exams.yml` 的 `exam_pipeline.py` 那一行最後加上 ` --only-law`，題庫就只保留法律科目（行政法、民法、法學知識、各種法規…），其他科目的試卷檔會被移除。

## 資料來源與授權
- 試題：考選部考畢試題。依著作權法第 9 條，依法令舉行之考試試題不得為著作權之標的。
- 法規：全國法規資料庫（https://law.moj.gov.tw/），依政府資料開放授權條款-第1版利用。
- 內容僅供學習參考，以官方公布為準。

## 檔案說明
| 檔案 | 用途 |
|---|---|
| `tools/exam_pipeline.py` | 抓題主程式（可中斷續跑） |
| `tools/parse_exam.py` | 解析單份試題／答案 PDF |
| `tools/build_laws.py` | 把全國法規資料庫的資料（API 下載的 zip 或 FalV.xml）轉成法規資料，並解析沿革（每次修了哪幾條） |
| `tools/infer_articles.py` | 推定「這題在考哪一條」（題目沒寫條號時，用正確答案的文字比對條文） |
| `tools/build_single.py` | 打包成單一 HTML 檔 |
| `data/ExamQandA_Csv.csv.gz` | 考選部官方清單（壓縮檔） |
| `laws/index.json` | 法規目錄（辨識題目中的法條用，法規排程會自動更新） |
| `docs/laws/` | 自動產生的法規資料（不要手動修改） |
| `docs/index.html` | 線上版讀書系統（只有程式；內建資料在 `docs/bundle/`） |
| `docs/bundle/` | 內建法規、題庫、示範資料（gzip，檔名帶內容雜湊：資料沒變檔名就不變） |
| `docs/demo.html` | 示範版入口，轉到 `./?demo=1`（和正式版共用同一份程式） |
| `docs/sw.js` | service worker：網站版斷網也打得開 |
| `tools/build_offline.py` | 把網站版包回「資料全包在裡面」的單一 HTML（下載版，file:// 直接打開） |
| `.github/workflows/build-offline.yml` | 下載版自動打包，放在 Releases 的「offline」頁 |
| `docs/exams/` | 自動產生的題庫（不要手動修改）；`artfreq.json` 是每條法條考過幾次 |
| `docs/exams/s/` | 題目搜尋的索引，題庫更新時由 `tools/build_search.py` 自動補上；要整份重做：`python3 tools/build_search.py docs/exams --full` |
| `docs/exams/units/` | 行政學每一題屬於哪個單元 |
| `docs/exams/fixes.json` | 許願板的「改正過的題目」：改好一題就加一筆，不用動 index.html。`d` 日期、`pid` 試卷編號、`no` 題號（申論用負數，整份試卷用 0）、`was` 原本錯在哪、`by` 是 `user`（考生回報）或 `self`（自己查到） |

## 網站版和下載版

- **網站版**：`docs/index.html` 只放程式（約 0.6MB），內建法規、題庫放在 `docs/bundle/`。只改程式時，git 每次只多存一份 index.html。
  改程式就直接改 `docs/index.html`；不要把資料再貼回 index.html。
- **示範版**：`demo.html` 會轉到 `./?demo=1`，程式看到 `window.DEMO` 就改用示範資料庫（studydb-demo）並載入 `bundle/demoseed-*.json.gz`。
- **下載版**：`python3 tools/build_offline.py docs 白紙六法.html --zip` 產生單一檔與 zip。推上 GitHub 後也會自動打包，
  下載網址：https://github.com/keigo733-nn/study-system/releases/tag/offline

## 和其他白紙工具怎麼接

| 從 → 到 | 怎麼接 |
|---|---|
| 考試行事曆 → 六法 | 六法直接讀 `calendar/exam-calendar-NNN.json`：選好類組就帶入考試日、報名期間提醒、官方改期自動跟著改。行事曆上的「帶到白紙六法」走 `#settings?examName=…&examDate=…` |
| 考試行事曆的國營、公股銀行、捷運、教師、升學、語文 | 行事曆網站讀 `docs/guoying/exams.json`，手機訂閱用 `docs/guoying/ics/`。`update-guoying`（雲端，每天）和 `update-guoying-mac`（自己的 Mac，週一、四）跑 `tools/fetch_guoying.py`；日期不對改 `tools/guoying_fix.json`，會蓋過程式讀到的。學測、分科、會考、統測、全民英檢每年對一次官方日程，寫在 `tools/yearly_exams.json` |
| 白紙書房 → 六法 | `#exam?subject=科目&sf=<13 位時間>`：直接看到第一題（畫面是 `#today?subject=科目`），做完「帶回白紙書房」用 `postMessage` 或 `#lf=…` 帶回題數和錯題 |
| 六法 → 白紙書房 | 設定頁「把考科帶到白紙書房」：`?from=liufa&subjects=甲\|乙&examName=…&examDate=…` |
| 六法 → 白紙打字 | 法條頁「⌨ 練打字」：`baizhi-typing/#art?t=標題&s=內文` |
| 白紙手邊、書房 → 六法 | `#laws?q=勞動基準法施行細則24`。手邊認得哪些法規寫在 `workdesk*.html` 的 `LIUFA_P`、`LAW_INDEX`，六法新增命令時要一起加 |
| 共用設定 | 同一個網域共用 `localStorage`：`skin`（配色）、`bz-big`（大字）、`bz-cal-star`（追蹤的考試） |

## 今天的份（`today.js`）

- 每天第一次打開首頁時排好，存在 kv 的 `dayPlan`，當天不變：複習（默寫＋錯題）→ 新條文（讀＋考過的題）→ 最弱的章節 → 不是法科的考科輪流；考前 14 天只複習錯的，考試當天不排新的。
- 在哪一頁做的都算數（聽 `qanswered` 事件）；兩台裝置同步時，做過的會合起來。
- 排好後先把今天要用的試卷抓到這台裝置，之後沒有網路也能做完。試卷快取只留最近用到的 250 份。
