# NBA AI 賽後報告

選一場 NBA 比賽，AI 根據真實 Box Score 寫成繁體中文賽後分析，再由程式逐一查核文章裡的每個數字。

## 特色
- **數字查核**：判斷每個數字在講哪位球員、哪項數據，再與 Box Score 比對，並直接標示在文章上。能抓出張冠李戴，不只檢查數字是否存在。
- **自動修正**：查到對不上的數字時，請 AI 修正一次後重新查核。
- **兩種讀者**：新手球迷版會解釋術語，數據分析版重視數據佐證。
- **資料驗證**：每場比賽先通過 35 項一致性檢查，未通過就不生成報告。

## 流程
```
選日期與比賽 → nba_api 抓資料 → 整理成 JSON → 35 項驗證
  → Python 預先算好重點 → OpenAI 撰寫 → 數字查核 →（有問題）修正一次 → 顯示
```

## 執行
```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # 填入 OPENAI_API_KEY 與 DEMO_ACCESS_CODE
.venv/bin/streamlit run app.py
```

| 指令 | 用途 |
|---|---|
| `python scripts/generate_report.py <game_id>` | 在本機生成報告 |
| `python scripts/prompt_experiment.py <game_id>` | 用三版 prompt 比較結果；加 `--recheck` 只重新查核 |
| `python scripts/fetch_games.py 2026-12-13` | 預先下載某天的比賽 |
| `python tests/test_fact_checker.py`、`python tests/test_app.py` | 測試（不會呼叫 OpenAI） |

## Prompt 實驗（3 場比賽，未經自動修正）
對不上數據的數字／文章中的數字總數：

| 模型 | v1 簡單指令 | v2 加上規則 | v3 再加上預算重點 |
|---|---|---|---|
| gpt-6.1-sol | 6 / 289 | 0 / 234 | 0 / 228 |
| gpt-4o-mini | 0 / 93 | 2 / 86 | 0 / 105 |

gpt-6.1-sol 的 6 個都是 AI 自行換算、資料中沒有的數字；gpt-4o-mini 的 2 個是真的寫錯。樣本只有 3 場，只能當作觀察，不能視為統計結論。

## 限制
- 只查核阿拉伯數字，不查中文數字，也不判斷文字推論是否合理。實際例子：gpt-4o-mini 曾寫「76人禁區以 42 分占優」，數字正確，但公鹿有 48 分，結論相反，查核器抓不到。
- 查核規則是依實際輸出逐步調整的，遇到新句型仍可能誤判或漏掉。
- `nba_api` 是非官方套件，雲端主機可能被 nba.com 封鎖；抓不到時改用 `data/` 內已存檔的比賽。
