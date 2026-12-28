"""check_scope.py 的各部分，一個檔管一件事。

changes.py        從 Git 找出改了哪些檔。
check.py          改動有沒有超出範圍、認領中的任務有沒有重疊。
cli.py            讀指令列。
front_matter.py   讀任務單開頭的設定；沒裝 PyYAML 也能讀。
report.py         累積問題，最後一起印。
scope.py          寫入範圍怎麼寫、兩個範圍有沒有重疊。
tasks.py          讀任務單。
"""
