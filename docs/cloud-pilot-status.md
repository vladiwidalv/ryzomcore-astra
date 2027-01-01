# Ryzom Core Astra: состояние облачного пилота

Контрольная точка от 1 января 2027 года, 19:41 МСК. Ветка `feature/core4-cloud-deploy` создана от `core4` (`b2fe4ede`).

## Что работает

| Часть | Состояние | Как проверено |
| --- | --- | --- |
| Сборочный образ | `ryzom-astra-build:24.04` (Ubuntu 24.04, GCC 13.3, CMake 3.31.11, MsQuic 2.6.3, luabind, Rust) | Образ собран, в нём собран весь код |
| Код | Собраны `client_dev`, `server_dev`, `tools`, `tools_xplat` (`servdash_cli`) | Бинарники лежат в `build_linux/*/bin` |
| Игровые данные | Пайплайн отработал, есть `sheet_id.bin`, данные шарда 7,1 ГБ, конфигурации служб | `configure.sh` завершился с кодом 0 |
| Веб-стек | MariaDB 9040, PHP-CGI 9041, nginx 9042 внутри контейнера | HTTP 301/200 через Caddy |
| База | `setup_cli.php install --dev`: домен `dev` (id 90), шард 901 `mainland`, игровой администратор `vladimir` (:DEV:) | Установщик завершился успешно |
| Игровой мир | Unifier и Mainland запущены: EGS, TS, IOS, GPMS, ИИ всех регионов, FES 01/02, SBS | Службы подключились, экземпляры ИИ поднялись |
| Вход по HTTPS | `https://176-108-243-156.sslip.io/login/r2_login.php` выдаёт cookie и адрес FES `176-108-243-156.sslip.io:47911` | Запрос входа с `clientApplication=dev` |
| QUIC | FES слушают UDP 42911 и 42912 с сертификатом Let's Encrypt от Caddy | Журнал FES: «Listening for QUIC connections» |

## Что не готово

1. Клиент для Windows не собран. Готовые клиенты из пакета 4.0-pre3 (`redist/ryzom_client_win_x64`) датированы 2022 годом и, скорее всего, несовместимы с сервером `core4`.
2. Клиент должен представляться приложением `dev`. С `core4` сервер возвращает ошибку 3007.
3. Ссылки Ring в ответе входа указывают на `http://web-app-ubuntu22-2:9042`. Нужно прописать публичное имя в `nel.domain.web_host` и `web_host_php`, а PHP за Caddy должен видеть HTTPS.
4. Учётные записи `player1` и `player2` не созданы: пароли для них сгенерированы, но в игре их пока нет.
5. После перезапуска контейнера ничего не запускается само: нет служб systemd, не восстанавливаются ссылка на сокет MariaDB и сессии tmux.
6. Правила iptables, закрывающие порты 9040–9042 снаружи, не сохраняются после перезагрузки ВМ.
7. В группе безопасности Cloud.ru не проверены входящие UDP 42911–42912 и 47911–47912.
8. Нет регулярных резервных копий. Пока сделана только разовая контрольная копия.
9. Редактор материалов (`nel/tools/3d/material_editor/icons.cpp:1250`) не собирается с Qt5: в нём вызывается `QIcon::pixmap(QSize, qreal)`, которой в Qt5 нет. Для сервера этот инструмент не нужен.
10. В данных есть предупреждения: у нескольких `*_attack.aiaction` фауны не найден родитель `default_fauna_attack_*.aiaction`. Их влияние на игру не проверено.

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
| `/opt/ryzom/secrets/accounts.env` | Пароли администраторов и игроков (root, 600) |
| `/opt/backups/woc-20270101-175408` | Резервная копия World of ClaudeCraft (Postgres, вики, Caddy, compose, .env) |
| `/opt/backups/ryzom-checkpoint-20270101-194144` | Контрольная точка Ryzom (MariaDB, Caddyfile, конфигурации шарда, iptables) |

Контейнер `ryzom` запущен с `--network host` и `--restart unless-stopped`. В нём три сессии tmux: `web`, `unifier` и `mainland` (`servdash_cli`: F7 запускает все службы, F8 останавливает все).

World of ClaudeCraft остановлена (`docker compose stop` в `/opt/eastbrook`), но не удалена. Чтобы вернуть её, восстановите Caddyfile из резервной копии WoC и выполните `docker compose start`.
