# Сдача DataDoctor

**[Открыть DataDoctor в Streamlit Community Cloud](https://ai-engineering-lab-2026-wwlekd7nmj7kydrwy3qcyf.streamlit.app)**

[Репозиторий на GitHub](https://github.com/dhueskk/ai-engineering-lab-2026) · [Запуск и архитектура проекта](README.md) · [Декларация использования ИИ](AI_MODELS.md)

В рамках задания реализованы CLI и интерфейс Streamlit для анализа CSV и XLSX, проверки качества данных, рекомендации и экспорт в HTML и JSON. [Коммит с реализацией и двумя workflow](https://github.com/dhueskk/ai-engineering-lab-2026/commit/5c617210f081d97321d628219fe384a1afa04295) прошёл оба процесса CI.

## Quality CI

[Конфигурация](.github/workflows/01-quality.yml) · [Список запусков](https://github.com/dhueskk/ai-engineering-lab-2026/actions/workflows/01-quality.yml) · [Успешный запуск № 47883810045](https://github.com/dhueskk/ai-engineering-lab-2026/actions/runs/47883810045)

В журнале задачи **Lint, format and test DataDoctor** видны команды и результаты трёх проверок. `ruff check` проверяет исходники, интерфейс, скрипт проверки отчётов и тесты. `ruff format --check --diff` проверяет форматирование и при расхождениях показывает diff. `pytest -v -ra` показывает результаты по отдельным тестам загрузки, анализа, рекомендаций, отчётов, CLI и Streamlit. Ошибка любой из команд приводит к неуспешному статусу workflow.

На коммите реализации также успешно прошёл [автоматический запуск по push № 47883702862](https://github.com/dhueskk/ai-engineering-lab-2026/actions/runs/47883702862). В опубликованной истории Quality CI оба запуска успешны.

## Project CI

[Конфигурация](.github/workflows/02-project.yml) · [Список запусков](https://github.com/dhueskk/ai-engineering-lab-2026/actions/workflows/02-project.yml) · [Успешный запуск № 47883772516](https://github.com/dhueskk/ai-engineering-lab-2026/actions/runs/47883772516)

Ручной запуск через **Actions → DataDoctor Project CI → Run workflow**. CLI обрабатывает [синтетические демоданные](data/demo.csv) и создаёт `report.html` и `report.json`. Перед публикацией [скрипт проверки](scripts/check_demo_reports.py) сверяет оба файла с [ожидаемыми результатами](data/demo.md). В архиве также находится `provenance.txt` с SHA-256 входного CSV, коммитом, номером попытки и ссылкой на запуск.

Скачайте [`datadoctor-analysis-report` (4,39 КБ)](https://github.com/dhueskk/ai-engineering-lab-2026/actions/runs/47883772516/artifacts/16088283842) или откройте его в разделе **Artifacts** на странице запуска. Для скачивания войдите в GitHub. Опубликованный архив доступен до 7 марта 2027 года по данным GitHub API.

## Сдача в Moodle

В ответ на задание отправьте ссылку на репозиторий <https://github.com/dhueskk/ai-engineering-lab-2026>. По [требованиям преподавателя](TASK.md) исходники, README, декларация ИИ, заполненный `SUBMISSION.md`, оба workflow и ссылки на результаты должны быть доступны из репозитория.
