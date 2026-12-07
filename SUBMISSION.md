# Сдача DataDoctor

[Репозиторий на GitHub](https://github.com/dhueskk/ai-engineering-lab-2026) · [Запуск и архитектура проекта](README.md) · [Декларация использования ИИ](AI_MODELS.md)

В рамках задания реализованы CLI и интерфейс Streamlit для анализа CSV и XLSX, собственные проверки качества данных, рекомендации и экспорт в HTML и JSON.

## Quality CI

[Конфигурация](.github/workflows/01-quality.yml) · [Список запусков](https://github.com/dhueskk/ai-engineering-lab-2026/actions/workflows/01-quality.yml)

В журнале задачи **Lint, format and test DataDoctor** есть отдельные шаги проверки Ruff, форматирования и Pytest. Тесты покрывают загрузку данных, аналитику, рекомендации, генерацию отчётов, CLI и Streamlit. Перед сдачей здесь нужна ссылка на успешный запуск для сдаваемого коммита и сведения о замечаниях, если они возникнут.

## Project CI

[Конфигурация](.github/workflows/02-project.yml) · [Список запусков](https://github.com/dhueskk/ai-engineering-lab-2026/actions/workflows/02-project.yml)

Запуск вручную через **Actions → DataDoctor Project CI → Run workflow**. Вход — `data/demo.csv`. После независимой проверки обоих отчётов откройте **Artifacts → datadoctor-analysis-report** в успешном запуске. В архиве находятся HTML, JSON и сведения о происхождении отчётов. Перед сдачей здесь нужны ссылки на успешный запуск и его артефакт.

Удалённые запуски запланированы после первого push с этими workflow.
