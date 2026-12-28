"""check_pack.py 的各部分，一個檔管一件事。

cases_files.py    故意放錯：封面、字幕、檔案路徑。
cases_words.py    故意放錯：文字、設定、AI 標示。
check.py          逐項檢查上架包，印出結果。
check_files.py    檢查封面圖和字幕檔。
check_upload.py   檢查 AI 標示和上傳設定。
check_words.py    檢查文字：章節、標題、關鍵字、社群貼文。
cli.py            上架包自查：檢查 <片>/youtube/ 裡的 metadata.md 與檔案有沒有漏項。2026-11-24 建立（Codex gpt-6.2-astra 審過）。
pack.py           一份上架包：文件內容、章節，和累積的檢查結果。
pictures.py       找封面圖，去掉重複的。
refs.py           找出文件提到的檔案，看在不在。
samples.py        自我測試用的正確範例。
selftest.py       故意放錯，確認每一項檢查都抓得到。
srt.py            檢查字幕檔的格式和時間。
trial.py          自我測試用的工具：做假的上架包、改壞它、比對結果。
words.py          讀 metadata.md 的章節，判斷聲明的寫法。
"""
