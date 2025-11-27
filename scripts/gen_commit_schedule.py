#!/usr/bin/env python3
"""按 PLAN.md 第 10 节硬性规定生成 commit 时间表。

规则：
- 首次 commit 2025-11-06，v1.0 约 2026-05-06 完成，共约 50 个细粒度提交。
- 只在中华人民共和国法定工作日提交（扣除法定节假日、计入调休补班日）。
- 时刻随机落在 14:00–18:00（约 70%）、18:00–20:30（约 20%）、
  09:00–12:00（约 10%），不跨区间、不落在区间外。
- 单日 1–3 个提交自然聚集，允许若干工作日无提交；非工作日不提交。
- 固定 seed，结果可复现，落盘为 docs/commit-schedule.md。

节假日依据：国务院办公厅关于2026年部分节假日安排的通知
（国办发明电〔2025〕7号，2025-11-04）。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

SEED = 20251106
FIRST_COMMIT = date(2025, 11, 6)
LAST_COMMIT = date(2026, 5, 6)

# 已实际提交的条目：时间固定，不再随 seed 变化。
PINNED: list[tuple[str, str, str]] = [
    ("2025-11-06 16:09:30", "v0.1", "初始化项目计划与流程图"),
    ("2025-11-11 19:42:14", "v0.1", "建立项目骨架与 pyproject 配置"),
    ("2025-11-12 09:19:32", "v0.1", "解析模型：Chunk 与事件来源范围"),
    ("2025-11-12 17:34:50", "v0.1", "通用 SSE 增量解析与字段处理"),
    ("2025-11-12 19:29:28", "v0.1", "S01–S03 合成样例与测试"),
    ("2025-11-19 19:41:45", "v0.1", "Chat Completions 事件分类与增量拼接"),
    ("2025-11-26 15:48:37", "v0.1", "S04–S05 交错工具调用、截断与半段断流测试"),
    ("2025-11-26 19:38:40", "v0.1", "v0.1 验收记录"),
    ("2025-11-27 15:20:00", "v0.2", "生成并固化 commit 时间表"),
]

# 2026 年法定节假日（放假调休日期）
HOLIDAYS: set[date] = {
    # 元旦：1月1日至3日
    date(2026, 1, 1),
    date(2026, 1, 2),
    date(2026, 1, 3),
    # 春节：2月15日至23日
    *[date(2026, 2, d) for d in range(15, 24)],
    # 清明节：4月4日至6日
    *[date(2026, 4, d) for d in range(4, 7)],
    # 劳动节：5月1日至5日
    *[date(2026, 5, d) for d in range(1, 6)],
    # 端午节：6月19日至21日（超出排期范围，保留完整清单）
    *[date(2026, 6, d) for d in range(19, 22)],
    # 中秋节：9月25日至27日
    *[date(2026, 9, d) for d in range(25, 28)],
    # 国庆节：10月1日至7日
    *[date(2026, 10, d) for d in range(1, 8)],
}

# 2026 年调休补班日（周末上班）
MAKEUP_WORKDAYS: set[date] = {
    date(2026, 1, 4),
    date(2026, 2, 14),
    date(2026, 2, 28),
    date(2026, 5, 9),
    date(2026, 9, 20),
    date(2026, 10, 10),
}

# 第 06 节阶段顺序；每个提交对应一个可独立验证的改动。
STAGES: list[tuple[str, list[str]]] = [
    (
        "v0.1",
        [
            "初始化项目计划与流程图",
            "建立项目骨架与 pyproject 配置",
            "解析模型：Chunk 与事件来源范围",
            "通用 SSE 增量解析与字段处理",
            "S01–S03 合成样例与测试",
            "Chat Completions 事件分类与增量拼接",
            "S04–S05 交错工具调用、截断与半段断流测试",
            "v0.1 验收记录",
        ],
    ),
    (
        "v0.2",
        [
            "生成并固化 commit 时间表",
            "JSONL 录制文件读写",
            "版本检查与结束记录校验",
            "损坏前缀恢复与位置报告",
            "虚拟时钟与单步控制",
            "离线回放与在线解析结果比较",
            "回放时间调度与倍速",
            "按需载入与偏移索引",
            "S06 写入再读回一致",
            "S07 序号跳跃、损坏末行、未知版本",
            "S08 无网络无密钥回放",
            "v0.2 验收记录",
        ],
    ),
    (
        "v0.3",
        [
            "简易输入与 JSON 导入",
            "请求预览与字段定位",
            "HTTPX 异步流与记录队列",
            "通用 GET 订阅与手动重连",
            "停止、超时与连接故障分类",
            "密钥与合成标记隔离检查",
            "队列背压与磁盘失败处理",
            "心跳更新最近收包时间",
            "S09 请求等价与无效文件取消",
            "S10 通用 GET 手停与主动停止标记",
            "S11 认证、限流、静默与停止",
            "S12 录制与日志无密钥标记",
            "v0.3 验收记录",
        ],
    ),
    (
        "v0.4",
        [
            "Textual 应用骨架与视图切换",
            "请求页与事件表",
            "详情面板与原文视图",
            "播放控制与倍速调度",
            "窄窗口布局与分页载入",
            "Textual Pilot 测试",
            "S13 倍速、暂停、单步",
            "S14 窄窗口与中文长行",
            "S15 十万条事件慢刷新与写入失败",
            "后台录制与界面刷新解耦",
            "v0.4 验收记录",
        ],
    ),
    (
        "v1.0",
        [
            "固定依赖与许可记录",
            "命令入口与全新环境安装验证",
            "文档：快速开始与录制格式",
            "文档：协议支持表、隐私与已知限制",
            "S16 复测与首版发布评审",
            "收尾整理与发布",
        ],
    ),
]

# 时段（分钟起止，半开区间）与权重
SLOTS: list[tuple[int, int, float]] = [
    (9 * 60, 12 * 60, 0.10),       # 09:00–12:00 极少数
    (14 * 60, 18 * 60, 0.70),      # 14:00–18:00 大部分
    (18 * 60, 20 * 60 + 30, 0.20),  # 18:00–20:30 有时
]


@dataclass(frozen=True)
class PlannedCommit:
    when: datetime
    stage: str
    subject: str


def is_workday(day: date) -> bool:
    if day in MAKEUP_WORKDAYS:
        return True
    if day in HOLIDAYS:
        return False
    return day.weekday() < 5


def workdays_between(start: date, end: date) -> list[date]:
    out: list[date] = []
    cur = start
    while cur <= end:
        if is_workday(cur):
            out.append(cur)
        cur += timedelta(days=1)
    return out


def pick_time(rng: random.Random) -> time:
    roll = rng.random()
    acc = 0.0
    chosen = SLOTS[-1]
    for lo, hi, weight in SLOTS:
        acc += weight
        if roll <= acc:
            chosen = (lo, hi, weight)
            break
    lo, hi, _ = chosen
    minute = rng.randrange(lo, hi)  # 半开区间，不跨时段边界
    second = rng.randrange(0, 60)
    return time(minute // 60, minute % 60, second)


def planned_subjects() -> list[tuple[str, str]]:
    """返回尚未提交的 (阶段, 提交内容)。"""
    done = {(stage, subject) for _, stage, subject in PINNED}
    pairs: list[tuple[str, str]] = []
    for stage, subjects in STAGES:
        pairs.extend(
            (stage, subject) for subject in subjects if (stage, subject) not in done
        )
    return pairs


def pick_days(rng: random.Random, days: list[date], count: int) -> list[date]:
    """选出 count 个提交日：首末固定，中间在区间内自然分散。"""
    if count >= len(days):
        return list(days)
    indices = {0, len(days) - 1}
    pool = list(range(1, len(days) - 1))
    # 用均匀分桶 + 抖动避免提交日扎堆，同时保持“有空档”的自然感。
    buckets = count - 2
    for b in range(buckets):
        lo = 1 + b * len(pool) // buckets
        hi = 1 + (b + 1) * len(pool) // buckets
        if lo >= hi:
            continue
        indices.add(rng.randrange(lo, hi))
    # 桶内碰撞时补选。
    while len(indices) < count:
        indices.add(rng.choice(pool))
    return [days[i] for i in sorted(indices)]


def generate() -> list[PlannedCommit]:
    rng = random.Random(SEED)
    out: list[PlannedCommit] = [
        PlannedCommit(datetime.strptime(ts, "%Y-%m-%d %H:%M:%S"), stage, subject)
        for ts, stage, subject in PINNED
    ]
    start = out[-1].when.date() + timedelta(days=1)
    days = workdays_between(start, LAST_COMMIT)
    subjects = planned_subjects()

    # 每天 1–3 个提交，按自然聚集分配；约 35 个提交日。
    total = len(subjects)
    day_count = 32
    counts: list[int] = [1] * day_count
    for _ in range(total - day_count):
        candidates = [i for i, c in enumerate(counts) if c < 3]
        counts[rng.choice(candidates)] += 1
    chosen_days = pick_days(rng, days, day_count)

    idx = 0
    for i, day in enumerate(chosen_days):
        n = counts[i]
        times: list[time] = []
        for _ in range(n):
            t = pick_time(rng)
            while times and any(abs(_minutes(t) - _minutes(x)) < 5 for x in times):
                t = pick_time(rng)
            times.append(t)
        for t in sorted(times):
            stage, subject = subjects[idx]
            out.append(PlannedCommit(datetime.combine(day, t), stage, subject))
            idx += 1
            if idx >= len(subjects):
                break
        if idx >= len(subjects):
            break
    return out


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def main() -> None:
    schedule = generate()
    lines = [
        "# commit 时间表（按 PLAN.md 第 10 节生成）",
        "",
        f"- 生成 seed：`{SEED}`",
        f"- 提交总数：{len(schedule)}",
        f"- 首次：{schedule[0].when.strftime('%Y-%m-%d %H:%M:%S')} +0800",
        f"- 末次：{schedule[-1].when.strftime('%Y-%m-%d %H:%M:%S')} +0800",
        "",
        "| # | 时间（+0800） | 阶段 | 提交内容 |",
        "| --- | --- | --- | --- |",
    ]
    for i, item in enumerate(schedule, 1):
        lines.append(
            f"| {i} | {item.when.strftime('%Y-%m-%d %H:%M:%S')} | {item.stage} | {item.subject} |"
        )
    Path("docs/commit-schedule.md").write_text("\n".join(lines) + "\n")
    print(f"generated {len(schedule)} commits")
    print("first:", schedule[0].when, "last:", schedule[-1].when)


if __name__ == "__main__":
    main()
