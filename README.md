# Pagesearch

Сервис на FastAPI находит ссылки внутри выбранных областей HTML и регистрирует страницы в Pagewatch. Для каждого источника задаются URL страницы и CSS-селектор контейнера. Первую проверку фоновый обработчик начинает после регистрации, следующие — по умолчанию через час после завершения предыдущей. Источники и очередь ссылок хранятся в PostgreSQL через Peewee.

## Запуск в Windows

Понадобятся Python 3.11 или новее, PostgreSQL и работающий Pagewatch. В PowerShell из каталога проекта установите зависимости.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Создайте базу данных один раз. В примере используется роль PostgreSQL `postgres`. Команда `createdb` входит в каталог `bin` PostgreSQL.

```powershell
createdb -h localhost -U postgres -W pagesearch
```

Задайте параметры для текущего окна PowerShell и запустите второй сервис на порту 8001. Подставьте пароль своей роли в строку подключения. Спецсимволы пароля в URL требуют процентного кодирования.

```powershell
$env:DATABASE_URL = 'postgresql://postgres:YOUR_PASSWORD@localhost:5432/pagesearch'
$env:PAGEWATCH_BASE_URL = 'http://localhost:8000'
$env:CHECK_INTERVAL_SECONDS = '3600'
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001
```

| Переменная среды | По умолчанию | Назначение |
|---|---|---|
| `DATABASE_URL` | `postgresql://localhost/pagesearch` | База Pagesearch. При запуске сервис создаёт таблицы |
| `PAGEWATCH_BASE_URL` | `http://localhost:8000` | Базовый адрес первого сервиса. Pagesearch добавляет к нему путь `/pages` |
| `CHECK_INTERVAL_SECONDS` | `3600` | Интервал проверки каждого источника в секундах, целое число от 1 |

После переноса Pagewatch задайте его новый адрес в `PAGEWATCH_BASE_URL` и перезапустите Pagesearch. Очередь продолжит отправку по новому адресу. Уже зарегистрированные URL сохраняют отметку о доставке.

## Регистрация источника

В другом окне PowerShell добавьте страницу. В примере Pagesearch выбирает блок постраничной навигации и передаёт в Pagewatch ссылки внутри него.

```powershell
$body = @{
    url = 'https://quotes.toscrape.com/'
    selector = 'ul.pager'
} | ConvertTo-Json

$source = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8001/sources' -ContentType 'application/json' -Body $body
Invoke-RestMethod -Uri "http://127.0.0.1:8001/sources/$($source.id)"
```

`POST /sources` возвращает ID источника. Повторный запрос с той же парой URL и селектора возвращает существующую запись. Для нескольких областей передайте CSS-селекторы через запятую, например `main .news, aside .related`. Некорректный селектор даёт HTTP 422.

`GET /sources/{id}` возвращает время последней попытки (`last_checked_at`), время следующей проверки (`next_check_at`), число уникальных ссылок при последнем успешном обходе (`link_count`) и ошибку последнего обхода (`last_error`). До первой проверки результат пуст. При отсутствии совпадений успешный обход даёт ноль ссылок. Интерактивная документация доступна по адресу `http://127.0.0.1:8001/docs`.

## Обработка ссылок

Pagesearch загружает статический HTML, находит все совпавшие контейнеры и читает `href` у вложенных элементов `<a>`. Для относительных ссылок учитываются конечный URL после перенаправлений и HTML-элемент `<base>`. Сервис принимает HTTP(S)-адреса, сохраняет строку запроса, удаляет фрагмент после `#` и пропускает ссылки только на якорь.

Каждый уникальный адрес попадает в очередь один раз для всех источников. Pagesearch отправляет в Pagewatch запрос `POST /pages` с JSON вида `{"url":"https://example.org/article"}` и сохраняет полученный ID страницы. При ошибке отправки ссылка остаётся в очереди до следующей попытки через минуту, даже если к тому времени она исчезла со страницы. Дальнейшие сравнения версий зарегистрированной страницы выполняет Pagewatch.

## Проверка

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
