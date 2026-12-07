# DataDoctor

**[Открыть DataDoctor в Streamlit Community Cloud](https://ai-engineering-lab-2026-wwlekd7nmj7kydrwy3qcyf.streamlit.app)**

DataDoctor анализирует CSV и XLSX перед дальнейшей работой с данными. Он показывает пропуски, дубликаты, типы столбцов, статистику, выбросы и корреляции, формирует рекомендации и экспортирует результаты в HTML и JSON.

В рамках задания разработаны загрузка и анализ таблиц, CLI, интерфейс Streamlit, генерация отчётов, тесты и два процесса GitHub Actions. История изменений показывает вклад в [коммите реализации](https://github.com/dhueskk/ai-engineering-lab-2026/commit/5c617210f081d97321d628219fe384a1afa04295). Демо использует синтетические данные, описанные в [data/demo.md](data/demo.md).

## Архитектура

- [`app.py`](app.py) и [`datadoctor/cli.py`](datadoctor/cli.py) предоставляют интерактивный и командный способы запуска.
- [`loading.py`](datadoctor/loading.py) читает CSV и XLSX. [`analysis.py`](datadoctor/analysis.py) вычисляет показатели, [`recommendations.py`](datadoctor/recommendations.py) формирует рекомендации по правилам, а [`models.py`](datadoctor/models.py) описывает структуру результата.
- [`reports.py`](datadoctor/reports.py) преобразует общий результат анализа в HTML и JSON. [Функциональные тесты](tests/datadoctor/) проверяют ядро и оба способа запуска.

## Локальный запуск

Требуется Python 3.12. Выполняйте команды из корня репозитория в активированном виртуальном окружении.

```bash
python -m pip install '.[ui,dev]'
python -m streamlit run app.py
```

В интерфейсе можно загрузить собственный файл или выбрать демоданные. После анализа скачайте HTML и JSON с панели результатов.

Для CLI достаточно `python -m pip install .`. В качестве выходного каталога укажите новый каталог.

```bash
python -m datadoctor.cli data/demo.csv --output-dir reports/demo
python scripts/check_demo_reports.py reports/demo
```

CLI записывает `report.html` и `report.json` в `reports/demo`. Вторая команда сверяет оба файла с ожидаемыми значениями для демонабора. Для своей таблицы укажите путь к CSV или XLSX. Справка по параметрам доступна через `python -m datadoctor.cli --help`.

## GitHub Actions

- [Quality CI](.github/workflows/01-quality.yml) запускается при push в `master`, при pull request и вручную. Ruff проверяет исходники, интерфейс, скрипт проверки отчётов и тесты. Pytest проверяет поведение проекта, включая загрузку и экспорт в Streamlit через AppTest. Команды, результаты и диагностика видны в соответствующих шагах запуска.
- [Project CI](.github/workflows/02-project.yml) запускается вручную на вкладке **Actions**. На чистом раннере CLI создаёт оба отчёта из `data/demo.csv`. Скрипт `scripts/check_demo_reports.py` независимо сверяет HTML и JSON с ожидаемыми результатами. После проверки в разделе **Artifacts** запуска появляется `datadoctor-analysis-report` с отчётами и `provenance.txt`. Этот файл связывает результат с датасетом по SHA-256, с коммитом и конкретным запуском. Артефакт хранится до 90 дней в пределах лимита настроек GitHub.

[Навигация для преподавателя](SUBMISSION.md) · [Декларация использования ИИ](AI_MODELS.md) · [Задание](TASK.md)
