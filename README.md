<p align="center">
  <img src="pics/logo.png" alt="МПК-Пересвет" width="100" />
</p>

<p align="center">
  <a href="https://opensource.org/licenses/Apache-2.0"><img src="https://img.shields.io/badge/License-Apache_2.0-blue.svg" alt="Лицензия Apache 2.0" /></a>
  <img src="https://img.shields.io/badge/Python-%3E%3D_3.12-3776AB?logo=python&logoColor=white" alt="Python &gt;= 3.12" />
  <img src="https://img.shields.io/badge/Ubuntu-%3E%3D_24.04-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu &gt;= 24.04" />
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose" />
  <a href="https://coveralls.io/github/mp-co-ru/peresvet?branch=dev"><img src="https://coveralls.io/repos/github/mp-co-ru/peresvet/badge.svg?branch=dev" alt="Coverage" /></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Grafana-12.4.0-F46800?logo=grafana&logoColor=white" alt="Grafana 12.4.0" />
  <img src="https://img.shields.io/badge/OpenLDAP-2.6-0A4B78" alt="OpenLDAP 2.6" />
  <img src="https://img.shields.io/badge/RabbitMQ-4.1.1-FF6600?logo=rabbitmq&logoColor=white" alt="RabbitMQ 4.1.1" />
  <img src="https://img.shields.io/badge/Redis-7.2.0-FF4438?logo=redis&logoColor=white" alt="Redis 7.2.0" />
  <img src="https://img.shields.io/badge/PostgreSQL-16.1-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 16.1" />
  <img src="https://img.shields.io/badge/FastAPI-0.162.4-009688?logo=fastapi&logoColor=white" alt="FastAPI 0.162.4" />
</p>

# МПК-Пересвет

Платформа для построения информационных систем, которые включают функции:
  - сбор данных из любых источников,
  - хранение истории данных,
  - визуализация данных,
  - мониторинг объектов в реальном времени,
  - настройка тревог и оповещений,
  - автоматизация действий по событиям и расписаниям,
  - расширение модели объекта под конкретную задачу.

Один каркас — от одного датчика до распределённой сети объектов.

Подробности — в [карточке продукта](https://mpcperesvet.matchpoint-consulting.ru/).
Пошаговый пример работы с платформой — в [базовом курсе уроков](https://mpcperesvet.matchpoint-consulting.ru/courses/01.base/).

# Запуск

Требования: Linux и [Docker](https://docs.docker.com/engine/install/) с плагином `docker compose`. После установки Docker выполните
[настройку прав](https://docs.docker.com/engine/install/linux-postinstall/), чтобы команды ниже работали без `sudo`.

Запускаем скрипт:
```bash
$ ./run_one_app.sh
```

> [!WARNING]
> <details>
> <summary>Внимание</summary>
>
> Поскольку [hub.docker.com](https://hub.docker.com) может быть недоступен, образы по умолчанию скачиваются с зеркала `https://registry.matchpoint-consulting.ru/v2/_catalog`.
> Чтобы во время загрузки переключиться на hub.docker.com, нажмите `Ctrl+I`.
>
> </details>

# Работа с платформой
[Курс уроков](https://mpcperesvet.matchpoint-consulting.ru/courses/01.base/).