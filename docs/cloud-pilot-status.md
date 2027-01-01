# Ryzom Core Astra: состояние облачного пилота

Состояние на 1 января 2027 года, 21:30 МСК. Ветка `feature/core4-cloud-deploy` создана от `core4` (`b2fe4ede`).

## Что работает

| Часть | Состояние | Как проверено |
| --- | --- | --- |
| Сборочный образ | `ryzom-astra-build:24.04` (Ubuntu 24.04, GCC 13.3, CMake 3.31.11, MsQuic 2.6.3, luabind, Rust) | Образ собран, в нём собран весь код |
| Код | Собраны `client_dev`, `server_dev`, `tools`, `tools_xplat` (`servdash_cli`) | Бинарники лежат в `build_linux/*/bin` |
| Игровые данные | Пайплайн отработал, есть `sheet_id.bin`, данные шарда 7,1 ГБ, конфигурации служб | `configure.sh` завершился с кодом 0 |
| Веб-стек | MariaDB 9040, PHP-CGI 9041, nginx 9042 внутри контейнера | HTTP 301/200 через Caddy |
| База | `setup_cli.php install --dev`: домен `dev` (id 90), шард 901 `mainland`, игровой администратор `vladimir` (:DEV:) | Установщик завершился успешно |
| Игровой мир | Unifier и Mainland запущены: EGS, TS, IOS, GPMS, ИИ всех регионов, FES 01/02, SBS | Службы подключились, экземпляры ИИ поднялись |
| Вход по HTTPS | `https://176-108-243-156.sslip.io/login/r2_login.php` выдаёт cookie, ссылки Ring ведут на публичное имя по HTTPS, адреса FES `:47911` и `:47912` | Запрос входа с `clientApplication=dev` для `vladimir`, `player1`, `player2` |
| QUIC | FES слушают UDP 42911 и 42912 с сертификатом Let's Encrypt от Caddy | Журнал FES: «Listening for QUIC connections» |
| Игроки | `player1` и `player2` созданы, пароли в `/opt/ryzom/secrets/accounts.env` | Вход проверен |
| Автозапуск | Служба systemd `ryzom-astra.service` (`deploy/systemd`) поднимает контейнер, ссылку на сокет MariaDB, сессии tmux и правила iptables для 9040–9042 | Служба включена и активна |
| Клиент для Windows | 32-битный клиент VS2008 (VC90) собран в контейнере `ryzom-astra-wine` (`deploy/docker/Dockerfile.wine`), без MsQuic, соединение по UDP | Клиент под Wine на ВМ вошёл как `player1`, FES принял соединение и cookie |
| Раздача клиента | `deploy/package_windows_client.sh` собирает `/opt/ryzom/dist/RyzomAstra.zip` (3,17 ГБ, 6,4 ГБ после распаковки): клиент, драйверы, VC90 CRT, 259 файлов .bnp, `client.cfg` | Caddy отдаёт архив по секретной ссылке `/download/<токен>/RyzomAstra.zip`, токен в `/opt/ryzom/secrets/download_token` |

## Исправления для сборки VC90

1. `nullptr` заменён на `NULL` в общем коде. Эмуляция `nullptr` для старого MSVC делала указатели в глобальных переменных динамически инициализируемыми. Из-за этого `ICommand::LocalCommands` обнулялся уже после регистрации команд, и клиент падал при запуске.
2. `CCallback`, созданный из пустого указателя на функцию, теперь пустой, как `std::function`. Раньше срабатывал `nlassert` в `callback.h`.
3. Внешнее определение `InterfaceVersion` в `sound_driver.cpp` убрано для MSVC до 2015 (ошибка LNK2005).

## Что не готово

1. В группе безопасности Cloud.ru нужно открыть входящие UDP 47911–47912 (и 42911–42912 для QUIC). Проверка клиента шла с самой ВМ, внешний UDP не проверен.
2. Клиент не проверен на реальном Windows: под Wine не загружается драйвер OpenGL (нет 3D в xvfb), поэтому дальше экрана входа тест не идёт.
3. Нет регулярных резервных копий. Есть разовые копии в `/opt/backups`.
4. Редактор материалов (`nel/tools/3d/material_editor/icons.cpp:1250`) не собирается с Qt5: в нём вызывается `QIcon::pixmap(QSize, qreal)`, которой в Qt5 нет. Для сервера этот инструмент не нужен.
5. В данных есть предупреждения: у нескольких `*_attack.aiaction` фауны не найден родитель `default_fauna_attack_*.aiaction`. Их влияние на игру не проверено.

## Как играть с Windows

1. Скачайте `RyzomAstra.zip` по ссылке с токеном и распакуйте в короткий путь, например `C:\Games\RyzomAstra`. Нужно около 10 ГБ свободного места.
2. Запустите `ryzom_client_r.exe` и войдите под своей учётной записью.
## Отличия от исходного плана

- ОС хоста осталась Ubuntu 22.04. Сборка и запуск идут в контейнере Ubuntu 24.04 (`deploy/docker/Dockerfile.build`).
- Данные взяты из пакета `ryzomcore-quickstart-4.0-pre3.7z` с cdn.ryzom.dev: около 13 МБ/с против примерно 0,5 МБ/с у Git LFS на GitHub с этой ВМ. Поверх пакета положены репозитории нужных версий (`deploy/sources.lock`).
- Shard Unifier подключается к MariaDB по `localhost`, то есть через `/var/run/mysqld/mysqld.sock`. В контейнере сделана ссылка на сокет Quick Start `/tmp/ryzom-runtime/ryzomcore_mysql_9040.sock`.

## Где что лежит на ВМ 176.108.243.156

| Путь | Назначение |
| --- | --- |
| `/opt/ryzom/root` | Корневая папка Quick Start (около 90 ГБ), в контейнере смонтирована как `/srv/ryzom` |
| `/opt/ryzom/root/code` | Форк, ветка `feature/core4-cloud-deploy` |
| `/opt/ryzom/dl` | Пакет 4.0-pre3 и его SHA-256 |
| `/opt/ryzom/qs2022` | Репозитории 2022 года из пакета, убраны в сторону |
| `/opt/ryzom/docker` | Контекст сборки образа |
| `/opt/ryzom/deploy/apply_public_host.sh` | Публичное имя, сертификат QUIC, Caddy, iptables |
| `/opt/ryzom/wine` | Инструменты VS2008 под Wine, внешние библиотеки, папка сборки клиента |
| `/opt/ryzom/dist` | Собранный клиент и архив для раздачи |
| `/opt/ryzom/secrets/accounts.env` | Пароли администраторов и игроков (root, 600) |
| `/opt/backups/woc-20270101-175408` | Резервная копия World of ClaudeCraft (Postgres, вики, Caddy, compose, .env) |
| `/opt/backups/ryzom-checkpoint-20270101-194144` | Контрольная точка Ryzom (MariaDB, Caddyfile, конфигурации шарда, iptables) |

Контейнер `ryzom` запущен с `--network host` и `--restart unless-stopped`. В нём три сессии tmux: `web`, `unifier` и `mainland` (`servdash_cli`: F7 запускает все службы, F8 останавливает все).

World of ClaudeCraft остановлена (`docker compose stop` в `/opt/eastbrook`), но не удалена. Чтобы вернуть её, восстановите Caddyfile из резервной копии WoC и выполните `docker compose start`.
