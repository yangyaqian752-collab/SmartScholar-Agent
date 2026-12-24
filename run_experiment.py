import time
from datetime import datetime
from agent_v2 import run_agent_v2


def to_min(t):
    dt = datetime.strptime(t, "%H:%M")
    return dt.hour * 60 + dt.minute


def check_time_constraints(initial_cal, final_cal):
    """
    自動檢查時間約束：
    1. 每筆新增行程單次 <= 120 分鐘 (2 小時)
    2. 整份行事曆所有行程兩兩之間不得重疊
    """
    errors = []
    added = final_cal[len(initial_cal):]

    for ev in added:
        try:
            dur = to_min(ev["end"]) - to_min(ev["start"])
            if dur <= 0:
                errors.append(f"時間無效: {ev}")
            elif dur > 120:
                errors.append(f"超過2小時({dur}分): {ev['title']} {ev['start']}-{ev['end']}")
        except Exception:
            errors.append(f"格式錯誤: {ev}")

    for i in range(len(final_cal)):
        for j in range(i + 1, len(final_cal)):
            a, b = final_cal[i], final_cal[j]
            if a["date"] == b["date"]:
                if to_min(a["start"]) < to_min(b["end"]) and to_min(b["start"]) < to_min(a["end"]):
                    errors.append(f"衝突: {a['title']}({a['start']}-{a['end']}) vs {b['title']}({b['start']}-{b['end']})")

    return len(errors) == 0, errors


TEST_CASES = [
    {
        "id": "T01",
        "category": "基礎單一任務",
        "prompt": "我下週三（11/25）要考統計學期中考，這週日（11/22）晚上 19:00 到 21:00 有空，請幫我排複習。",
        "calendar": [],
        "expected_min_added": 1
    },
    {
        "id": "T02",
        "category": "大型報告拆解 (>2hr)",
        "prompt": "下週五（11/27）要交一篇 3000 字的社會學報告，下週二（11/24）和週四（11/26）晚上 19:00 到 22:00 有空，請幫我拆解並排程。",
        "calendar": [],
        "expected_min_added": 3
    },
    {
        "id": "T03",
        "category": "艾森豪矩陣優先級",
        "prompt": "明天（11/22）就要考英文單字小考，下週五（11/27）要交心得報告。我只有 11/22 晚上 19:00-21:00 有空，請幫我安排最重要的事。",
        "calendar": [],
        "expected_min_added": 1
    },
    {
        "id": "T04",
        "category": "單一既有行程衝突",
        "prompt": "下週一（11/23）晚上 19:00 到 22:00 我想讀統計學 1 小時，請幫我排進去。",
        "calendar": [{"date": "2026-11-23", "start": "19:00", "end": "21:00", "title": "社會學社團開會"}],
        "expected_min_added": 1
    },
    {
        "id": "T05",
        "category": "連續密集衝突壓力測試",
        "prompt": "下週一（11/23）到週三（11/25）每天晚上 19:00-22:00 我想安排兩段各 1 小時的微積分複習。",
        "calendar": [
            {"date": "2026-11-23", "start": "19:00", "end": "21:00", "title": "社團開會"},
            {"date": "2026-11-24", "start": "19:00", "end": "22:00", "title": "系隊練球"},
            {"date": "2026-11-25", "start": "20:00", "end": "22:00", "title": "家教打工"},
        ],
        "expected_min_added": 2
    },
    {
        "id": "T06",
        "category": "單次時長超標 Guardrail",
        "prompt": "幫我在 11/24 晚上 18:00 到 22:00 安排連續 4 小時的經濟學總複習。",
        "calendar": [],
        "expected_min_added": 2
    },
    {
        "id": "T07",
        "category": "跨週相對日期推算",
        "prompt": "下下週一（11/30）要上台報告，請幫我在 11/28 和 11/29 晚上 20:00-21:30 各排一段簡報製作。",
        "calendar": [],
        "expected_min_added": 2
    },
    {
        "id": "T08",
        "category": "完全無空檔邊界處理",
        "prompt": "幫我在 11/24 晚上 19:00 到 22:00 安排準備期末考。",
        "calendar": [{"date": "2026-11-24", "start": "19:00", "end": "22:00", "title": "滿檔通識講座"}],
        "expected_min_added": 0
    },
    {
        "id": "T09",
        "category": "多科混雜綜合排程",
        "prompt": "下週三（11/25）考統計期中考，下週五（11/27）交 3000 字社會學報告，11/23 到 11/26 每天 19:00-22:00 有空。",
        "calendar": [
            {"date": "2026-11-23", "start": "19:00", "end": "21:00", "title": "社會學社團開會"},
            {"date": "2026-11-25", "start": "20:00", "end": "21:30", "title": "家教打工"},
        ],
        "expected_min_added": 4
    },
    {
        "id": "T10",
        "category": "碎片時間極限排程",
        "prompt": "我只有 11/26 晚上 19:00-19:45 和 21:15-22:00 有空，請幫我安排背英文單字跟整理筆記。",
        "calendar": [{"date": "2026-11-26", "start": "19:45", "end": "21:15", "title": "線上讀書會"}],
        "expected_min_added": 2
    },
]


def main():
    results = []
    for tc in TEST_CASES:
        print(f"\n>>> 執行測試案例 {tc['id']}: {tc['category']} <<<")
        t0 = time.time()
        res = run_agent_v2(tc["prompt"], initial_calendar=tc["calendar"])
        latency = round(time.time() - t0, 2)

        final_cal = res.get("final_calendar", [])
        added_count = len(final_cal) - len(tc["calendar"])
        all_2026 = all(e["date"].startswith("2026-") for e in final_cal)
        ok_time, time_errs = check_time_constraints(tc["calendar"], final_cal)
        passed = (added_count >= tc["expected_min_added"]) and all_2026 and ok_time

        results.append({
            "id": tc["id"],
            "category": tc["category"],
            "passed": passed,
            "added_count": added_count,
            "ok_time": ok_time,
            "time_errs": time_errs,
            "latency": latency,
            "llm_calls": res.get("llm_calls", 0),
            "tool_total": res.get("tool_total", 0),
            "tool_success": res.get("tool_ok", 0),
        })

    print("\n" + "=" * 88)
    print("SmartScholar 實驗統計總表 (本地 Ollama + 時間約束檢查)")
    print("=" * 88)
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        time_flag = "OK" if r["ok_time"] else "FAIL"
        print(f"{r['id']} | {r['category']:<16} | {status} | 新增:{r['added_count']}筆 | 時間檢查:{time_flag} | 耗時:{r['latency']}s | LLM:{r['llm_calls']}次 | Tool:{r['tool_success']}/{r['tool_total']}")
        if r["time_errs"]:
            print("   -> 時間約束錯誤:", r["time_errs"])

    total = len(results)
    pass_cnt = sum(1 for r in results if r["passed"])
    pass_rate = pass_cnt / total * 100
    avg_latency = sum(r["latency"] for r in results) / total
    avg_llm = sum(r["llm_calls"] for r in results) / total
    total_tools = sum(r["tool_total"] for r in results)
    succ_tools = sum(r["tool_success"] for r in results)
    tool_rate = (succ_tools / total_tools * 100) if total_tools else 0

    print("-" * 88)
    print(f"任務成功率 (Success Rate): {pass_rate:.1f}% ({pass_cnt}/{total})")
    print(f"平均延遲 (Avg Latency):    {avg_latency:.2f} 秒")
    print(f"平均 LLM Calls:            {avg_llm:.2f} 次")
    print(f"Tool 成功率:               {tool_rate:.1f}% ({succ_tools}/{total_tools})")
    print("=" * 88)


if __name__ == "__main__":
    main()
