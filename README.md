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
   ```bash
   git clone [https://github.com/yangyaqian752-collab/SmartScholar-Agent.git](https://github.com/yangyaqian752-collab/SmartScholar-Agent.git)
   cd SmartScholar-Agent
