"""gemini_router.py 的各部分，一個檔管一件事。

api.py            和 Gemini API 打交道：連線設定、錯誤分類、讀回應。
budget.py         預算上限。
call.py           送出請求；失敗時照順序換下一個模型。
cli.py            讀指令列。
keys.py           挑用哪一把金鑰；私密任務不能用免費的。
ledger.py         花費帳本，放在專案外面。
pricing.py        價目表和費用估算。
routing.py        看任務挑模型和備援順序。
"""
