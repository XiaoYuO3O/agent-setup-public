"""上架包自查：檢查 <片>/youtube/ 裡的 metadata.md 與檔案有沒有漏項。2026-11-24 建立（Codex gpt-6.2-astra 審過）。

用法（專案根目錄，要有 Pillow 的 Python，例 C:\\AI\\Voice\\venv\\Scripts\\python.exe）：
  python agent/skills/upload-pack/scripts/check_pack.py <片>/youtube
  python agent/skills/upload-pack/scripts/check_pack.py --selftest      改這支腳本之後跑：合成一份好的包，再逐項改壞，確認每一種都抓得到
回傳碼：0＝自動查得到的都沒問題；1＝有不通過；2＝沒檢查到（找不到資料夾或 metadata.md、沒有 Pillow）。
★ 回傳 0 不代表可以上架：「要人看」的項目這支查不了，一定要逐項看過。

自動查的（都是作者實際漏過的）：
  標題剛好 10 個、第 1 個標 ★；SEO 頓號版與逗號版都有、是同一批詞、15–20 個不重複、逗號版 ≤500 字元；
  社群貼文有內容、沒有表情符號；實際要貼的說明欄裡有 AI 生成標示（指名的說明欄 txt 要找得到）；
  上傳設定的瀏覽權限寫的是「私人」、「已變更或合成的內容／AI 使用」寫的是勾「是」，而且沒有互相矛盾的寫法；
  cover.png 是 1280x720；可上傳的封面（剛好 16:9）有 3 張不一樣的；
  要上傳的 srt 找得到（有寫路徑的照路徑找），每一段都有完整的起訖時間與台詞。
只能提醒人看的：說明欄主體字數與前 100 字有沒有主關鍵字、章節時間碼、社群貼文裡的網址是不是只在「第一則留言」、
  封面上的字與手、★1 標題跟選定的封面主標有沒有呼應、配樂署名、畫面裡的真人若是 H3 生成有沒有寫。
已知限制（Codex 第二十輪列的，都不擋使用；報告裡有對應的「要人看」）：
  - srt 某一段同時漏了空行與時間碼時，那一段跟上一段的多行台詞長得一樣，分不出來；台詞本身含「-->」會被誤判成有問題；
    時間碼的分、秒寫到 60 以上不會被抓。srt 都是各片的 make_srt 腳本產生、不是手打，上傳後在字幕編輯器核對段數。
  - 封面只改一小塊字或局部換色，縮圖比對可能當成同一張；所以三張封面要人看過確實是三個不同的概念。
  - 有寫路徑的檔名只在這支片的資料夾範圍內找，但資料夾配置不照「短片/<片>/…」時範圍可能偏大。
  - 標題那一行只有序號沒有字時，可能把下一行當成它的內容。
  - 回歸測試檢查的是「該抓的有抓到」，同一個壞包多報幾項不算錯。"""

from __future__ import annotations

import io
import sys

from .check import check, report
from .selftest import selftest


def main():
    if hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    if sys.argv[1] == "--selftest":
        return selftest()
    try:
        rc, res = check(sys.argv[1])
    except Exception as e:  # noqa: BLE001  讀檔失敗（被鎖住、權限、編碼）不要整支當掉，照「沒檢查到」回報
        print(f"ERROR：檢查到一半出錯，沒檢查完（{type(e).__name__}：{e}）")
        return 2
    report(sys.argv[1], rc, res)
    return rc
