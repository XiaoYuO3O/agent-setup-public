"""publish_public_mirror.py 的各部分，一個檔管一件事。

cli.py            讀指令列。
config.py         哪些檔不公開、哪些一定要有。
leaks.py          發佈前找有沒有殘留的個人資料或金鑰。
publish.py        檢查快照，推到公開 repo。
tree.py           複製一份乾淨的檔，換掉個人資料。
"""
