# SmartScholar-Agent

SmartScholar 是一款專為大學生設計的智慧課業拆解與時間管理 ReAct AI Agent，基於 Python 與 Google GenAI SDK (`google-genai`) 開發。系統能將口語課業需求結合艾森豪矩陣評估優先級、自動拆解大型報告任務，並透過行事曆工具偵測時間衝突與單次讀書時長護欄（<= 2.0 小時）。

## 專案目錄結構
- `agent.py`：指定作業 2 原型版（Before 對照組）
- `agent_v2.py`：指定作業 3/4 最終強化版（含模型路由、狀態隔離、迴圈控制與 Guardrails）
- `run_experiment.py`：10 項自動化基準測試腳本（T01–T10）
- `requirements.txt`：Python 相依套件清單
- `Containerfile`：Podman 容器化建置設定檔
- `documents/`：期末專案規劃文件與技術報告 PDF

## 系統需求（System Requirements）
- Python 3.10+ 或 Podman 容器環境
- 有效的 Google Gemini API Key（`GEMINI_API_KEY`）

## 安裝與設定（Installation & Configuration）
1. 下載專案：
   git clone https://github.com/yangyaqian752-collab/SmartScholar-Agent.git
   cd SmartScholar-Agent

2. 安裝相依套件：
   pip install -r requirements.txt

3. 設定環境變數：
   - Windows CMD：
     set GEMINI_API_KEY=你的API金鑰
   - Linux / macOS / Google Colab：
     export GEMINI_API_KEY="你的API金鑰"

## Podman 容器編譯與執行（Build & Run）
podman build -t smartscholar-agent .
podman run --rm -e GEMINI_API_KEY="你的API金鑰" smartscholar-agent

## 本機執行與自動化測試（Run & Test）
執行強化版主程式：
python agent_v2.py

執行 10 項基準測試腳本：
python run_experiment.py

## 預期輸出（Expected Output）
執行 run_experiment.py 後，終端機會依序印出 T01–T10 測試案例的執行追蹤，並於末尾輸出實驗統計總表（包含任務成功率、平均延遲、平均 LLM 呼叫次數與 Tool 成功率）。

## 除錯建議（Troubleshooting）
- API_KEY_INVALID 錯誤：請確認 GEMINI_API_KEY 為 Google AI Studio 發行之有效金鑰且未包含多餘引號。
- 429 Resource Exhausted（速率限制）：免費層級 API 在連續測試時可能觸發每分鐘請求上限，建議在測試迴圈間加上 time.sleep(5) 後重試。
