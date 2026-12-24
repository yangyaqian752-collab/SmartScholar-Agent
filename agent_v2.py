import copy
import json
import os
from datetime import datetime
from openai import OpenAI

# 預設連本地 Ollama，不需要 API Key
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
MODEL_NAME = os.getenv("LOCAL_MODEL", "qwen2.5:7b")

client = OpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama")

SYSTEM_PROMPT = """你是一個幫大學生排讀書計畫的助手 SmartScholar。
今天是 2026-11-21（星期六），請把「明天」、「下週一」等相對日期都換算成 2026 年的 YYYY-MM-DD。
規則：
1. 排行程之前，一定要先呼叫 get_calendar_events 查那天有沒有其他事。
2. 單次讀書不能超過 2 小時，遇到長報告（例如 3000 字）要自己拆成好幾個小段。
3. 重要又急的事（像明天要考的試）優先排。
4. 如果工具回傳衝突或超過時間上限，請照提示換個時段或拆短，不要一直重試同一個錯的時間。
5. 全部排完再整理成表格給使用者看。
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_calendar_events",
            "description": "查詢某一天已經排好的行程",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "日期，格式 YYYY-MM-DD"}
                },
                "required": ["date"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "add_study_schedule",
            "description": "新增一段讀書或寫報告的行程（單次不能超過 2 小時）",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_name": {"type": "string"},
                    "date": {"type": "string", "description": "YYYY-MM-DD"},
                    "start_time": {"type": "string", "description": "HH:MM"},
                    "end_time": {"type": "string", "description": "HH:MM"},
                    "priority": {"type": "string", "description": "重要且緊急 / 重要不緊急"}
                },
                "required": ["task_name", "date", "start_time", "end_time", "priority"]
            }
        }
    }
]


def _to_minutes(t_str):
    dt = datetime.strptime(t_str, "%H:%M")
    return dt.hour * 60 + dt.minute


def _is_overlap(s1, e1, s2, e2):
    return _to_minutes(s1) < _to_minutes(e2) and _to_minutes(s2) < _to_minutes(e1)


def run_agent_v2(user_prompt, initial_calendar, max_turns=12):
    # 每次跑都深拷貝，避免跟別的測試互相污染
    working_calendar = copy.deepcopy(initial_calendar)
    failed_attempts = set()
    llm_calls = 0
    tool_total = 0
    tool_ok = 0

    def handle_get_events(date):
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            return {"status": "error", "message": "日期格式錯了，請用 YYYY-MM-DD"}, False
        events = [e for e in working_calendar if e["date"] == date]
        return {"status": "success", "date": date, "existing_events": events}, True

    def handle_add_schedule(task_name, date, start_time, end_time, priority):
        key = (date, start_time, end_time)
        if key in failed_attempts:
            return {"status": "blocked_by_loop_control", "message": "這個時段剛才已經失敗過了，不要再試，請換別的時間。"}, False

        try:
            datetime.strptime(date, "%Y-%m-%d")
            s_min = _to_minutes(start_time)
            e_min = _to_minutes(end_time)
        except ValueError:
            failed_attempts.add(key)
            return {"status": "error", "message": "日期或時間格式錯誤，請用 YYYY-MM-DD 和 HH:MM"}, False

        if e_min <= s_min:
            failed_attempts.add(key)
            return {"status": "error", "message": "結束時間必須晚於開始時間"}, False

        # 護欄：單次不能超過 2 小時 (120 分鐘)
        if e_min - s_min > 120:
            failed_attempts.add(key)
            return {"status": "error", "message": "單次讀書超過 2 小時了，請拆成兩段 <= 2 小時的行程"}, False

        # 檢查衝突
        same_day = [e for e in working_calendar if e["date"] == date]
        for ev in same_day:
            if _is_overlap(start_time, end_time, ev["start"], ev["end"]):
                failed_attempts.add(key)
                occupied = ", ".join([f"{x['start']}-{x['end']}({x['title']})" for x in same_day])
                return {
                    "status": "conflict",
                    "message": f"時段衝突！那天已被佔用的時間有：{occupied}，請改排其他空檔。"
                }, False

        new_ev = {
            "date": date,
            "start": start_time,
            "end": end_time,
            "title": f"[{priority}] {task_name}"
        }
        working_calendar.append(new_ev)
        return {"status": "success", "added_event": new_ev}, True

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt}
    ]

    final_reply = ""
    for _ in range(max_turns):
        llm_calls += 1
        resp = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            tools=TOOLS,
            temperature=0.1
        )
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            final_reply = msg.content or ""
            break

        for tc in msg.tool_calls:
            tool_total += 1
            fn_name = tc.function.name
            try:
                args = json.loads(tc.function.arguments)
            except Exception:
                args = {}

            if fn_name == "get_calendar_events":
                res, ok = handle_get_events(args.get("date", ""))
            elif fn_name == "add_study_schedule":
                res, ok = handle_add_schedule(
                    args.get("task_name", "讀書"),
                    args.get("date", ""),
                    args.get("start_time", ""),
                    args.get("end_time", ""),
                    args.get("priority", "重要不緊急")
                )
            else:
                res, ok = {"status": "error", "message": "未知工具"}, False

            if ok:
                tool_ok += 1

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(res, ensure_ascii=False)
            })

    return {
        "final_calendar": working_calendar,
        "reply": final_reply,
        "llm_calls": llm_calls,
        "tool_ok": tool_ok,
        "tool_total": tool_total
    }


if __name__ == "__main__":
    sample_cal = [
        {"date": "2026-11-23", "start": "19:00", "end": "21:00", "title": "社會學社團開會"}
    ]
    prompt = "我下週三(11/25)考統計，下週一晚上 19:00-22:00 有空，幫我排複習。"
    out = run_agent_v2(prompt, sample_cal)
    print(out["reply"])
    print("\n行事曆結果：", out["final_calendar"])
