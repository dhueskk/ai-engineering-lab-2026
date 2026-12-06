import csv
from pathlib import Path
from statistics import mean

PASS_SCORE = 60


def load_data(path):
    records = []
    seen = set()

    with Path(path).open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)

        required = {"student_id", "subject", "score"}

        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Missing required columns")

        for row in reader:
            student_id = row["student_id"].strip()
            subject = row["subject"].strip()
            score = int(row["score"])

            if not student_id or not subject:
                raise ValueError("Empty student ID or subject")

            if not 0 <= score <= 100:
                raise ValueError("Score must be between 0 and 100")

            key = (student_id, subject)

            if key in seen:
                raise ValueError("Duplicate student result")

            seen.add(key)

            records.append({
                "student_id": student_id,
                "subject": subject,
                "score": score,
            })

    if not records:
        raise ValueError("Dataset is empty")

    return records


def analyze(records):
    if not records:
        raise ValueError("Dataset is empty")

    students = {}
    subjects = {}

    for record in records:
        student_id = record["student_id"]
        subject = record["subject"]
        score = record["score"]

        students.setdefault(student_id, []).append(score)
        subjects.setdefault(subject, []).append(score)

    student_results = []

    for student_id, scores in sorted(students.items()):
        student_results.append({
            "student_id": student_id,
            "average": round(mean(scores), 2),
            "passed": all(score >= PASS_SCORE for score in scores),
        })

    passed = sum(item["passed"] for item in student_results)

    return {
        "total_students": len(students),
        "total_records": len(records),
        "average_score": round(
            mean(record["score"] for record in records), 2
        ),
        "passed_students": passed,
        "retake_students": len(students) - passed,
        "pass_rate": round(passed / len(students) * 100, 2),
        "subjects": {
            subject: round(mean(scores), 2)
            for subject, scores in sorted(subjects.items())
        },
        "students": student_results,
    }
