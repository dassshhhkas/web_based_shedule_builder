# Backend 1 — Неделя 2 (что готово и как этим пользоваться)

## Сделано по задачам недели 2

1. **Список семестров и активный семестр**
   - `GET /api/semesters` (параметр `include_archived=true` по умолчанию; можно `false`)
   - `GET /api/semesters/active` (возвращает активный неархивный; если активный не выставлен, но есть неархивные — назначает самый свежий; если все архивированы/пусто — `404`)
2. **Создание и переключение активного семестра**
   - `POST /api/semesters` (`name`, `make_active`)
   - `POST /api/semesters/{semester_id}/activate`
   - `PATCH /api/semesters/{semester_id}` (`name`, `is_active`, `is_archived`; противоречивые комбинации отклоняются `400`)
   - Активный семестр всегда один (`is_active=True`, `is_archived=False`).
3. **Хранение метаданных загруженных файлов и прогонов**
   - Новая таблица `stored_files` (модель `StoredFile` в `backend/app/models_files.py`):
     `semester_id`, `run_id` (nullable), `kind`, `original_name`, `stored_path`, `size_bytes`, `sha256`, `content_type`, `created_at`.
     Создаётся автоматически на старте (`Base.metadata.create_all`), изменения `main.py` не требуются.
   - Поля прогона хранятся в существующей таблице `runs` (`semester_id` есть с недели 1).
   - Сервисные функции для Б2/Б3 — `backend/app/storage.py` (см. ниже).
   - Чтение метаданных файлов через API:
     - `GET /api/semesters/{semester_id}/files?run_id=&kind=&limit=&offset=` (работает и для архивных семестров; диск не трогает).
4. **Подготовка архивирования без удаления прогонов и файлов**
   - `POST /api/semesters/{semester_id}/archive` (и `PATCH` с `{"is_archived": true}`).
   - Архивирование **не удаляет** анкеты, прогоны, записи `stored_files` и файлы на диске — меняются только флаги семестра.
   - Если архивируется активный семестр, активным автоматически становится самый свежий оставшийся неархивный семестр (если есть; иначе активного нет).
   - Архивный семестр нельзя активировать (`400`), но можно читать.

## Как подключить Бэкенду 2 и Бэкенду 3 (без изменения `semester_id` между семестрами)

### Б2 (анкеты): брать семестр через `storage.resolve_semester`
```python
from fastapi import HTTPException
from backend.app import storage

# Внутри хендлера (semester_id — из query/path, может быть None -> активный семестр):
try:
    semester = storage.resolve_semester(db, semester_id=semester_id, allow_archived=False)
except storage.SemesterNotFoundError as e:
    raise HTTPException(status_code=404, detail=str(e))
except storage.SemesterArchivedError as e:
    raise HTTPException(status_code=400, detail=str(e))
```
Все запросы анкет фильтровать по `WishEntry.semester_id == semester.id` (и ставить `semester.id` при создании).

### Б3 (прогоны): метаданные прогона и файлы через `storage`
```python
from backend.app import storage

# 1) Создать запись прогона (semester_id=None -> активный семестр; для архивного бросит ошибку)
run = storage.create_run_metadata(
    db,
    semester_id=semester_id,
    strategy="two_phase",
    max_time_sec=900.0,
    courses_name="courses.xlsx",
    rooms_name="rooms.xlsx",
    desires_name="wishes.xlsx",
    pe_name="physical-education.xlsx",
)

# 2) Папка прогона на диске — совместима с текущим worker.py Б3 (<storage>/runs/<run_id>)
run_dir = storage.default_run_dir(run.id)
# Если Б3 захочет папки по семестрам (<storage>/semesters/<sid>/runs/<rid>), есть
# storage.semester_run_dir(run.semester_id, run.id), но тогда Б3 нужно поправить
# проверку runs_root в worker.py (сейчас worker отклоняет пути вне <storage>/runs).
storage.update_run_metadata(db, run.id, run_dir=str(run_dir), status="running")

# 3) После завершения run_pipeline(...):
run = storage.apply_pipeline_result(db, run, pipeline_output)  # выставит status='done', счётчики и запишет StoredFile
# При ошибке:
storage.update_run_metadata(db, run.id, status="failed", error_message=str(err))

# Чтение списка/статуса строго по семестру:
runs, total = storage.list_runs_metadata(db, semester_id, status=None, limit=50, offset=0)
run = storage.get_run_metadata(db, run_id, semester_id=semester_id)  # 404, если прогон другого семестра

# Метаданные файлов (загрузки или артефакты):
storage.record_file(db, semester_id=run.semester_id, run_id=run.id, kind="courses", stored_path=path)
```
`kind` для файлов: `courses`, `rooms`, `wishes`, `pe`, `data_json`, `result_json`, `schedule_xlsx` (можно свои строки до 50 символов).

## Важное замечание про удаление (не менял, т.к. `models.py` общий)
В `models.py` из недели 1 у `Semester` стоят `relationship(..., cascade="all, delete-orphan")` и `ForeignKey(..., ondelete="CASCADE")` для `wishes`/`runs`. Я **не добавлял** эндпоинтов удаления семестра, а архивирование работает только через флаги. Если кто-то добавит `DELETE` для семестров — его надо блокировать или делать soft-delete (архив), чтобы не стереть прогоны/файлы.
