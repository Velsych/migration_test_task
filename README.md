<div id="header" align="center">
  <img src="https://media0.giphy.com/media/v1.Y2lkPTc5MGI3NjExd3F3MHFnNXd2cXN3amVybnY4OXE3Y3RsMjVpeWEzcmZuem93NnYxayZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/Y5GlGjo5ut42cMEapq/giphy.gif" width="200"/>
</div>

# Migration Tool

Утилита для синхронизации структуры двух PostgreSQL баз данных.

Исходная база данных считается **эталонной**. Целевая база данных изменяется так, чтобы её структура стала ближе к структуре исходной базы.

Проект использует:

- **SQLAlchemy** — для подключения к базам и чтения структуры таблиц;
- **Alembic Operations** — для изменения структуры таблиц без написания raw SQL вручную;
- **PostgreSQL** — основная поддерживаемая СУБД;
- **uv** — для установки зависимостей и запуска проекта;
- **Docker Compose** — для локального запуска двух PostgreSQL контейнеров.

## Что делает мигратор

Мигратор сравнивает структуру исходной и целевой БД и выполняет следующие операции:

- создаёт таблицы, которых нет в целевой БД;
- добавляет столбцы, которых нет в целевой БД;
- изменяет существующие столбцы, если отличаются тип, `nullable`, `default` или `comment`;
- если тип столбца изменился, старый столбец не приводится к новому типу напрямую, а переименовывается в `*_deprecated`, после чего создаётся новый столбец с правильным типом;
- лишние столбцы в целевой БД по умолчанию **игнорируются**;
- при включении флага `--delete-extra-columns` лишние столбцы **не удаляются**, а переименовываются в `*_deprecated`, чтобы сохранить данные.

## Сохранение данных

Данные не удаляются.

Если в целевой БД есть лишний столбец, то по умолчанию он просто игнорируется.

Если запустить мигратор с флагом `--delete-extra-columns`, лишний столбец:

```text
old_column
```

он будет переименован в:

```text
old_column_deprecated
```

Если тип существующего столбца изменился, например:

```text
column1 TEXT -> column1 INTEGER
```

мигратор сделает так:

```text
column1             -> column1_deprecated
column1 INTEGER     -> новый столбец с правильным типом
```

Старые данные сохраняются в столбце `column1_deprecated`.

## Ограничения

Мигратор предназначен для синхронизации структуры таблиц и столбцов. Он не является полноценной системой версионированных миграций и не хранит историю изменений в таблице `alembic_version`.

Также он не синхронизирует полностью все возможные объекты PostgreSQL, например:

- триггеры;
- views;
- stored procedures;
- сложные constraints;
- индексы, если они не реализованы отдельно;
- права доступа;
- расширения PostgreSQL.

Перед запуском на реальной базе рекомендуется сделать backup.

## Требования

Для запуска проекта нужны:

- Python 3.11+;
- uv;
- Docker;
- Docker Compose;
- PostgreSQL driver для SQLAlchemy.

Если используется URL вида:

```text
postgresql+psycopg2://...
```

нужен пакет:

```bash
psycopg2-binary
```

Если используется URL вида:

```text
postgresql+psycopg://...
```

нужен пакет:

```bash
psycopg
```

## Установка

Установить зависимости проекта:

```bash
make install
```

или напрямую:

```bash
uv sync
```

## Запуск PostgreSQL через Docker

В проекте используется `docker-compose.yml` с двумя PostgreSQL базами:

- `db` — исходная база `VMS`, порт `5432`;
- `db2` — целевая база `VMS2`, внешний порт `2345`.

Запуск контейнеров:

```bash
make docker-start
```

или напрямую:

```bash
docker compose up -d
```

После запуска будут доступны подключения:

```text
Источник:
postgresql+psycopg2://Alsy:1337@localhost:5432/VMS

Цель:
postgresql+psycopg2://Alsy:1337@localhost:2345/VMS2
```

## Makefile команды

### install

Устанавливает зависимости проекта через `uv`:

```bash
make install
```

Выполняет:

```bash
uv sync
```

### docker-start

Запускает PostgreSQL контейнеры:

```bash
make docker-start
```

Выполняет:

```bash
docker compose up -d
```

### migration_start

Запускает `main.py` без аргументов:

```bash
make migration_start
```

Выполняет:

```bash
uv run python main.py
```

Такой запуск сработает только если в `main.py` заданы значения по умолчанию или аргументы передаются другим способом. В текущем CLI `--source-url` и `--target-url` обязательны.

### migration_docker_run

Запускает миграцию для баз из Docker Compose:

```bash
make migration_docker_run
```

Выполняет:

```bash
uv run python main.py \
  --source-url postgresql+psycopg2://Alsy:1337@localhost:5432/VMS \
  --target-url postgresql+psycopg2://Alsy:1337@localhost:2345/VMS2
```

## CLI аргументы

### --source-url

URL исходной базы данных. Эта база считается эталонной.

Пример:

```bash
--source-url postgresql+psycopg2://Alsy:1337@localhost:5432/VMS
```

### --target-url

URL целевой базы данных. Её структура будет изменяться.

Пример:

```bash
--target-url postgresql+psycopg2://Alsy:1337@localhost:2345/VMS2
```

### --schema

Название PostgreSQL схемы.

По умолчанию:

```text
public
```

Пример:

```bash
--schema public
```

### --no-alter-existing-columns

Отключает изменение существующих столбцов.

Если флаг указан, мигратор не будет изменять тип, `nullable`, `default` и `comment` у уже существующих столбцов.

Пример:

```bash
uv run python main.py \
  --source-url postgresql+psycopg2://Alsy:1337@localhost:5432/VMS \
  --target-url postgresql+psycopg2://Alsy:1337@localhost:2345/VMS2 \
  --no-alter-existing-columns
```

### --delete-extra-columns

Несмотря на название, этот флаг **не удаляет данные**.

Если флаг не указан, лишние столбцы в целевой БД просто игнорируются.

Если флаг указан, лишние столбцы переименовываются в `*_deprecated`, чтобы структура стала ближе к эталонной, но данные остались сохранены.

Пример:

```text
old_column -> old_column_deprecated
```

Пример использования:

```bash
--delete-extra-columns
```

### --deprecated-suffix

Задаёт суффикс для переименования лишних или несовместимых столбцов.

По умолчанию:

```text
_deprecated
```

Пример:

```bash
--deprecated-suffix _old
```

Тогда:

```text
column1 -> column1_old
```

## Пример безопасного запуска

```bash
uv run python main.py \
  --source-url postgresql+psycopg2://Alsy:1337@localhost:5432/VMS \
  --target-url postgresql+psycopg2://Alsy:1337@localhost:2345/VMS2 \
  --schema public
```

В этом режиме:

- новые таблицы будут созданы;
- новые столбцы будут добавлены;
- отличающиеся столбцы будут обработаны;
- лишние столбцы в целевой БД будут проигнорированы;
- данные в старых столбцах будут сохранены.

## Пример запуска с переименованием лишних столбцов

```bash
uv run python main.py \
  --source-url postgresql+psycopg2://Alsy:1337@localhost:5432/VMS \
  --target-url postgresql+psycopg2://Alsy:1337@localhost:2345/VMS2 \
  --schema public \
  --delete-extra-columns
```

В этом режиме лишние столбцы не удаляются, а переименовываются в `*_deprecated`. Данные в них сохраняются.

## Структура проекта

Примерная структура проекта:

```text
.
├── main.py
├── migration.py
├── docker-compose.yml
├── Makefile
├── pyproject.toml
└── README.md
```

### main.py

Точка входа в приложение. Содержит CLI через `argparse`, принимает параметры подключения и запускает мигратор.

### migration.py

Содержит класс `MigrationTool`, который сравнивает структуру исходной и целевой PostgreSQL баз и применяет изменения к целевой базе.

### docker-compose.yml

Поднимает две PostgreSQL базы для локальной проверки мигратора.

### Makefile

Содержит короткие команды для установки зависимостей, запуска Docker и запуска миграции.

## Рекомендуемый порядок работы

1. Установить зависимости:

```bash
make install
```

2. Запустить базы:

```bash
make docker-start
```

3. Убедиться, что исходная база содержит эталонную структуру.

4. Запустить миграцию:

```bash
make migration_docker_run
```

5. Проверить структуру целевой базы.

## Важно

Перед запуском на production-базе обязательно сделайте backup.

Мигратор изменяет структуру целевой базы напрямую. История миграций Alembic не сохраняется, потому что Alembic используется как библиотека операций, а не как полноценная migration-система с папкой `versions`.
