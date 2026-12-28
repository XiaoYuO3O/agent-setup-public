"""transcribe_media.py 的各部分，一個檔管一件事。

cli.py            讀指令列。
gpu.py            找顯示卡需要的檔，決定用顯示卡還是 CPU。
groq_api.py       用 Groq 雲端轉文字（使用者要求才用）。
job.py            處理一個檔：轉文字、存檔、上字幕。
media.py          找影音檔、看長度、抽出聲音。
subtitles.py      把字幕放進影片。
text.py           字幕和逐字稿的格式。
whisper.py        在本機轉文字。
"""
