import os
import copy
import time
import json
from datetime import datetime
from google import genai
from google.genai import types

if not os.environ.get("GEMINI_API_KEY"):
    raise ValueError("請先設定 GEMINI_API_KEY 環境變數再執行程式。")

client = genai.Client(http_options={'timeout': 30000})

DEFAULT_CALENDAR = [
    {"date": "2026-11-23", "start": "19:00", "end": "21:00", "title": "社會學社團開會"},
    {"date": "2026-11-25", "start": "20:00", "end": "21:30", "title": "家教打工"},
]

SYSTEM_INSTRUCTION = """
你是 SmartScholar，一位專為大學生設計的智慧課業與時間管理 AI 助手。
今天基準日期是 2026-11-21（星期六），所有相對日期（如「下週一」、「下週三」）皆必須嚴格以此基準日期推算為 2026 年的正確日期（YYYY-MM-DD）。

你的核心任務流程：
1. 分析使用者輸入的所有作業、報告與考試，評估其 Deadline 與「艾森豪矩陣」優先順序（重要且緊急、重要不緊急、緊急不重要、不重要不緊急）。
2. 凡是預估超過 2 小時的大型任務（如 3000 字報告），必須主動拆解成多個 1～1.5 小時的具體子步驟。
3. 在安排時間前，必須先呼叫 `get_calendar_events` 查詢目標日期的既有行程，避開衝突時段。
4. 確認空檔後，呼叫 `add_study_schedule` 將子任務逐一寫入行事曆。若工具回傳衝突或時長過長錯誤，請參考工具回傳的「建議空檔提示」調整時間，嚴禁重複呼叫已失敗的相同時段。
5. 所有任務排定後，向學生總結一份清晰的週讀書計畫表。
"""

def get_valid_text_models() -> list[str]:
    """【技術強化 1：精準模型路由】過濾掉 TTS、Image、Embedding 等不支援推理與工具呼叫的模型"""
    preferred_order = [
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.0-flash",
        "gemini-flash-latest",
    ]
    available = [
        m.name.replace("models/", "")
        for m in client.models.list()
        if "gemini" in m.name.lower()
        and not any(bad in m.name.lower() for bad in ["embedding", "tts", "image", "audio", "vision"])
    ]
    sorted_models = [m for m in preferred_order if m in available]
    sorted_models += [m for m in available if m not in sorted_models]
    return sorted_models[:4]


def run_agent_v2(user_prompt: str, initial_calendar: list[dict] = None, max_turns: int = 12) -> dict:
    """
    【技術強化 2 & 3：State Management + Loop Control + Smart Error Handling】
    回傳結構化實驗指標（耗時、LLM Calls、Tool 成功率、最終輸出），方便自動化評估。
    """
    start_time = time.time()
    base_calendar = copy.deepcopy(initial_calendar if initial_calendar is not None else DEFAULT_CALENDAR)
    candidates = get_valid_text_models()

    for model_name in candidates:
        working_calendar = copy.deepcopy(base_calendar)
        failed_attempts = set()
        metrics = {
            "model_used": model_name,
            "llm_calls": 0,
            "tool_calls_total": 0,
            "tool_calls_success": 0,
            "loop_terminated_by_limit": False,
        }

        def get_calendar_events(date: str) -> str:
            """查詢指定日期已排定的行事曆事件。"""
            metrics["tool_calls_total"] += 1
            print(f"  [Tool Call] get_calendar_events(date='{date}')")
            try:
                datetime.strptime(date, "%Y-%m-%d")
            except ValueError:
                err = {"status": "error", "message": "日期格式錯誤，請使用 YYYY-MM-DD 格式。"}
                return json.dumps(err, ensure_ascii=False)

            events = [e for e in working_calendar if e["date"] == date]
            metrics["tool_calls_success"] += 1
            result = {"status": "success", "date": date, "existing_events": events}
            print(f"  [Observation] {result}")
            return json.dumps(result, ensure_ascii=False)

        def add_study_schedule(task_name: str, date: str, start_time: str, end_time: str, priority: str) -> str:
            """將拆解後的讀書或作業子任務排入行事曆，並自動檢查時間衝突與單次讀書時長限制。"""
            metrics["tool_calls_total"] += 1
            print(f"  [Tool Call] add_study_schedule(task='{task_name}', date='{date}', time='{start_time}-{end_time}')")

            attempt_key = (date, start_time, end_time)
            if attempt_key in failed_attempts:
                err = {
                    "status": "blocked_by_loop_control",
                    "message": f"系統攔截：{date} {start_time}-{end_time} 剛剛已經嘗試過且失敗，請勿重複嘗試相同時段，請改排其他日期或時段！"
                }
                print(f"  [Loop Control] {err['message']}")
                return json.dumps(err, ensure_ascii=False)

            try:
                datetime.strptime(date, "%Y-%m-%d")
                t_start = datetime.strptime(start_time, "%H:%M")
                t_end = datetime.strptime(end_time, "%H:%M")
            except ValueError:
                failed_attempts.add(attempt_key)
                return json.dumps({"status": "error", "message": "日期或時間格式錯誤，日期需為 YYYY-MM-DD，時間需為 HH:MM。"}, ensure_ascii=False)

            duration_hours = (t_end - t_start).total_seconds() / 3600
            if duration_hours <= 0:
                failed_attempts.add(attempt_key)
                return json.dumps({"status": "error", "message": "結束時間必須晚於開始時間。"}, ensure_ascii=False)

            if duration_hours > 2.0:
                failed_attempts.add(attempt_key)
                err = {
                    "status": "error",
                    "message": f"單次排程 {duration_hours} 小時過長！單次讀書區塊不得超過 2.0 小時，請拆分成兩個 <= 2 小時的區塊。"
                }
                print(f"  [Guardrail] {err['message']}")
                return json.dumps(err, ensure_ascii=False)

            for event in working_calendar:
                if event["date"] == date:
                    if not (end_time <= event["start"] or start_time >= event["end"]):
                        failed_attempts.add(attempt_key)
                        day_events = sorted([e for e in working_calendar if e["date"] == date], key=lambda x: x["start"])
                        occupied_str = ", ".join([f"{e['start']}-{e['end']}({e['title']})" for e in day_events])
                        err = {
                            "status": "conflict",
                            "message": f"時段衝突！{date} {start_time}-{end_time} 與「{event['title']}」重疊。當日已佔用時段為：[{occupied_str}]，請直接選擇未重疊的空檔。"
                        }
                        print(f"  [Conflict] {err['message']}")
                        return json.dumps(err, ensure_ascii=False)

            new_event = {
                "date": date,
                "start": start_time,
                "end": end_time,
                "title": f"[{priority}] {task_name}"
            }
            working_calendar.append(new_event)
            metrics["tool_calls_success"] += 1
            result = {"status": "success", "added_event": new_event}
            print(f"  [Observation] {result}")
            return json.dumps(result, ensure_ascii=False)

        try:
            print(f"\n[System] 正在連線模型: {model_name} ...")
            tool_map = {
                "get_calendar_events": get_calendar_events,
                "add_study_schedule": add_study_schedule,
            }
            contents = [types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)])]
            config = types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                tools=[get_calendar_events, add_study_schedule],
                temperature=0.1,
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            )

            for turn in range(max_turns):
                metrics["llm_calls"] += 1
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                candidate_content = response.candidates[0].content
                contents.append(candidate_content)

                function_calls = [p.function_call for p in candidate_content.parts if p.function_call]
                if not function_calls:
                    latency = round(time.time() - start_time, 2)
                    metrics["latency_sec"] = latency
                    metrics["final_calendar"] = working_calendar
                    metrics["output_text"] = response.text
                    metrics["success"] = True
                    return metrics

                tool_response_parts = []
                for fc in function_calls:
                    fn = tool_map.get(fc.name)
                    if fn:
                        fn_result = fn(**fc.args)
                    else:
                        fn_result = json.dumps({"status": "error", "message": f"未知工具: {fc.name}"})
                    tool_response_parts.append(
                        types.Part.from_function_response(
                            name=fc.name,
                            response={"result": fn_result}
                        )
                    )
                contents.append(types.Content(role="user", parts=tool_response_parts))

            metrics["loop_terminated_by_limit"] = True
            metrics["latency_sec"] = round(time.time() - start_time, 2)
            metrics["final_calendar"] = working_calendar
            metrics["output_text"] = "已達到最大推理步數上限，系統已安全終止並保留目前排定之行程。"
            metrics["success"] = False
            return metrics

        except Exception as e:
            print(f"[Skip] {model_name} 執行異常 ({e})，切換下一個模型...")
            continue

    return {
        "success": False,
        "latency_sec": round(time.time() - start_time, 2),
        "llm_calls": 0,
        "tool_calls_total": 0,
        "tool_calls_success": 0,
        "output_text": "所有候選模型皆無法連線。",
    }

if __name__ == "__main__":
    sample_prompt = (
        "我下週三（11/25）要考統計學期中考，下週五（11/27）要交一篇 3000 字的社會學報告。"
        "我下週一（11/23）到週四（11/26）每天晚上 19:00 到 22:00 有空，請幫我把這週的讀書計畫排進行事曆！"
    )
    res = run_agent_v2(sample_prompt)
    print("\n" + "=" * 60)
    print(f"[Final Output]\n{res['output_text']}")
    print("=" * 60)
    print(f"[Metrics] 耗時: {res['latency_sec']}s | LLM Calls: {res['llm_calls']} | Tool 成功率: {res['tool_calls_success']}/{res['tool_calls_total']}")
