# Post searcher

Семантический поиск по постам [паблика VK](https://vk.com/overhear) с RAG-суммаризацией через LLM.

## Демонстрация

![Demo](./assets/demo.gif)

## Архитектура

```
VK API  →  parser  →  vk_posts.json  →  indexer  →  Qdrant
                                                       ↑
                                                 api (FastAPI)
                                                       ↑
                                             static (веб-интерфейс)
```

Посты паблика собираются через VK API, режутся на чанки, кодируются в векторные эмбеддинги и загружаются в [Qdrant](https://qdrant.tech/). Поверх этого — FastAPI-сервис с обычным векторным поиском (`/search`) и режимом «спросить и получить ответ со ссылками на источники» (`/ask`), где LLM отвечает строго на основе найденных постов.

| Компонент | Файл | Что делает |
|---|---|---|
| Парсер | `src/parser/parser.py` | Выгружает посты со стены паблика через `wall.get` и сохраняет их в `vk_posts.json` |
| Индексатор | `src/indexer/qdrant.py` | Режет тексты постов на чанки, кодирует их моделью `intfloat/multilingual-e5-base`, загружает в Qdrant |
| API | `src/api/app.py` | Кодирует поисковый запрос той же моделью, ищет ближайшие чанки в Qdrant, дедуплицирует результаты по посту; в `/ask` дополнительно прогоняет найденные посты через LLM (`deepseek-ai/DeepSeek-V4-Flash` через io.intelligence) |
| Фронтенд | `static/` | HTML/CSS/JS-страница поверх API |

## Стек

- Python, FastAPI
- Qdrant — векторная БД
- sentence-transformers (`intfloat/multilingual-e5-base`) — эмбеддинги
- OpenAI SDK — клиент к io.intelligence API (RAG-суммаризация)
- Docker

## Запуск

### 1. Переменные окружения

Создайте `.env` в корне проекта:

```env
VK_TOKEN=your_vk_access_token
IOINTELLIGENCE_API_KEY=your_io_intelligence_api_key
```

`VK_TOKEN` нужен только для парсера, `IOINTELLIGENCE_API_KEY` — для эндпоинта `/ask`.

### 2. Сбор данных

Запускайте из корня проекта — парсер сохраняет результат по пути `src/parser/vk_posts.json`, откуда его позже прочитает индексатор:

```bash
pip install -r requirements.txt
python src/parser/parser.py
```

Домен паблика задаётся константой `DOMAIN` в `parser.py`.

### 3. Поднять сервисы и наполнить Qdrant

```bash
docker compose up --build
```

Поднимутся три контейнера:

| Сервис    | Порт      | Назначение |
|-----------|-----------|---|
| `qdrant`  | 6333/6334 | Векторная БД, хранит эмбеддинги постов |
| `indexer` | —         | Разово читает `vk_posts.json`, режет на чанки, кодирует и загружает в коллекцию `vk_posts`, затем завершает работу |
| `api`     | 8001      | FastAPI + веб-интерфейс |

Индексатор при каждом запуске полностью пересобирает базу заново — старые данные удаляются, новые загружаются с нуля.

### 4. Проверка

Посмотреть данные в Qdrant можно через встроенный дашборд: [http://localhost:6333/dashboard](http://localhost:6333/dashboard): в разделе Collections необходимо выбрать `vk_posts`.

Веб-интерфейс — [http://localhost:8001](http://localhost:8001).

### 5. Переиндексация после обновления данных

```bash
python src/parser/parser.py
docker compose up --build indexer
```

### 6. Остановка

```bash
docker compose down
```

Данные Qdrant и модель эмбеддингов кешируются в Docker-volume и не теряются при остановке контейнеров.  
Чтобы удалить их полностью:

```bash
docker compose down -v
```

## API

### `POST /search`

Векторный поиск по постам.

```json
{ "query": "успех и мотивация", "top_k": 10 }
```

Ответ — список найденных постов с оценкой релевантности, ссылкой и текстом.

### `POST /ask`

Поиск + суммаризация LLM на основе найденных постов, со ссылками на источники.

```json
{ "query": "успех и мотивация", "top_k": 5 }
```

### `GET /health`

Проверка готовности сервиса (загружена ли модель эмбеддингов).