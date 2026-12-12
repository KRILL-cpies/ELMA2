"""Пересчитать маршруты и переходы и сверить их с файлами для сдачи."""

import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read_log(input_path):
    cases = defaultdict(list)
    with input_path.open(encoding="utf-8-sig", newline="") as stream:
        for event in csv.DictReader(stream):
            event["EventIndex"] = int(event["EventIndex"])
            event["Timestamp"] = datetime.fromisoformat(event["Timestamp"])
            event["Amount"] = Decimal(event["Amount"])
            cases[event["ProcessInstanceId"]].append(event)
    for history in cases.values():
        history.sort(key=lambda event: event["EventIndex"])
    return cases


def verify_table(name, headers, rows):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        expected = [tuple(map(str, row)) for row in rows]
        if next(reader, None) != list(headers) or list(map(tuple, reader)) != expected:
            raise SystemExit(f"Пересчёт не совпал с файлом {name}.")


def main():
    parser = argparse.ArgumentParser(description="Сверить результаты по журналу закупок")
    default = next((p for p in (ROOT / "students.csv", ROOT.parent / "students.csv")
                    if p.is_file()), ROOT / "students.csv")
    parser.add_argument("--input", type=Path, default=default, help="исходный students.csv")
    args = parser.parse_args()
    if not args.input.is_file():
        parser.error("Укажите путь к исходному students.csv из задания через --input.")
    cases = read_log(args.input)
    events = [event for history in cases.values() for event in history]
    assert len({event["EventId"] for event in events}) == len(events)
    task_ids = [event["TaskId"] for event in events if event["EventType"] == "task_completed"]
    assert all(task_ids) and len(set(task_ids)) == len(task_ids)
    assert all(len(names) == 1 for names in group_activity_names(events).values())

    variants = defaultdict(list)
    edges = Counter()
    edge_results = Counter()
    activity_cases = Counter()
    outcomes = Counter()
    amounts_by_branch = defaultdict(list)
    for case_id, history in cases.items():
        assert [event["EventIndex"] for event in history] == list(range(1, len(history) + 1))
        assert all(a["Timestamp"] <= b["Timestamp"] for a, b in zip(history, history[1:]))
        assert len({event["Amount"] for event in history}) == 1
        assert len({event["TemplateVersion"] for event in history}) == 1
        assert history[0]["EventType"] == "process_started"
        assert history[-1]["EventType"] == "process_completed"
        assert all(event["EventType"] == "task_completed" for event in history[1:-1])

        route = tuple(event["ActivityName"] for event in history)
        variants[route].append(case_id)
        activity_cases.update(set(route))
        edges.update(zip(route, route[1:]))
        edge_results.update(
            (a["ActivityName"], a["Result"], b["ActivityName"])
            for a, b in zip(history, history[1:])
        )
        returns = route.count("Доработка заявки")
        additional = route.count("Дополнительное согласование")
        outcomes[history[-1]["Result"], returns, additional] += 1
        if history[-1]["Result"] == "fulfilled":
            amounts_by_branch[additional].append(history[0]["Amount"])

    ranked = sorted(variants.items(), key=lambda item: (-len(item[1]), item[0]))
    assert sum(map(len, variants.values())) == len(cases)
    assert sum(edges.values()) == len(events) - len(cases)
    verify_table(
        "Маршруты.csv",
        ("Variant", "Route", "NumberOfCases", "Share"),
        (
            (f"V{index}", " > ".join(route), len(ids), f"{len(ids) / len(cases):.6f}")
            for index, (route, ids) in enumerate(ranked, 1)
        ),
    )
    verify_table(
        "student_transitions.csv",
        ("SourceActivity", "TargetActivity"),
        sorted(edges),
    )

    print("Обе таблицы совпали с пересчётом по исходному журналу.")
    print(f"Cases: {len(cases)}; events: {len(events)}; tasks: {len(task_ids)}")
    print("Versions:", sorted({event["TemplateVersion"] for event in events}))
    print("Activity case coverage:", activity_cases)
    print("Outcome, return count, additional approvals:", outcomes)
    for additional, amounts in sorted(amounts_by_branch.items()):
        print(f"Additional approvals={additional}: {len(amounts)}, range {min(amounts)} .. {max(amounts)}")
    print("Direct transitions (occurrence count, source, source result, target):")
    for edge, count in edge_results.most_common():
        print(count, *edge, sep=" | ")
    print("Full variants (variant, case count, example case, sequence):")
    for index, (route, ids) in enumerate(ranked, 1):
        print(f"V{index}", len(ids), ids[0], " > ".join(route), sep=" | ")


def group_activity_names(events):
    names = defaultdict(set)
    for event in events:
        names[event["ActivityId"]].add(event["ActivityName"])
    return names


if __name__ == "__main__":
    main()
