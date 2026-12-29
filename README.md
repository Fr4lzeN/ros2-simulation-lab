# ROS 2 Humble и Gazebo Fortress в Docker

В одном образе собраны колёсные роботы, дроны X3 и X4, а также Aerostack2 для
автоматических полётов. Gazebo открывается в браузере через noVNC. ROS, Gazebo
и X-сервер отдельно устанавливать не нужно.

## Первый запуск с Docker

Нужны Linux-контейнеры, [Docker Compose v2](https://docs.docker.com/compose/install/)
и доступ в интернет для сборки. На Windows включите в Docker Desktop
[WSL 2](https://docs.docker.com/desktop/features/wsl/) и выберите Linux-контейнеры.
На macOS запустите Docker Desktop, на Linux подойдёт Docker Engine с плагином Compose.

В PowerShell или терминале откройте каталог с [compose.yaml](compose.yaml).
Соберите образ и запустите общую сцену с пятью роботами.

```sh
docker compose build
docker compose up team
```

Оставьте терминал открытым. Перейдите на [http://127.0.0.1:6080](http://127.0.0.1:6080)
и дождитесь, когда в окне Gazebo появятся модели. Нажмите **Полёт**, выберите **X4**
и удерживайте `R`. Когда высота начнёт расти, отпустите клавишу. Дрон должен зависнуть.

**Запускайте по одной сцене.** В режиме `web` они используют один порт.
Для остановки нажмите `Ctrl+C` в терминале с Gazebo.
Команда `docker compose --profile "*" down`
остановит и удалит контейнеры всех [профилей Compose](https://docs.docker.com/compose/how-tos/profiles/)
в проекте. Образ сохранится.

## Запуск на Mac с Podman

На этом Mac уже есть виртуальная машина Podman `ros2-lab-arm`, образ симулятора
и Docker Compose v2.39.4 в `.local/docker-compose`. Из каталога проекта
запустите X4 в долине.

```sh
./sim-mac run x4 --world drone_valley --quality lite
```

Скрипт [sim-mac](sim-mac) при необходимости запустит виртуальную машину
и напечатает адрес веб-панели. Откройте его на Mac без SSH-туннеля.
Для остальных команд заменяйте `python3 sim.py` на `./sim-mac`.
Команда `./sim-mac stop` остановит сцену и оставит виртуальную машину включённой.
Если в ней больше ничего не работает,
[выключите её](https://docs.podman.io/en/latest/markdown/podman-machine-stop.1.html)
командой `podman machine stop ros2-lab-arm`.

На другом Mac понадобятся Python 3, Podman и отдельный исполняемый файл
Docker Compose v2. Виртуальная машина, образ и `.local/docker-compose`
в Git не входят. [Создайте машину](https://docs.podman.io/en/latest/markdown/podman-machine-init.1.html)
командой `podman machine init ros2-lab-arm` или укажите имя существующей
в переменной `LAB_MACHINE`. Если Compose установлен в другом месте,
задайте в `LAB_COMPOSE` полный путь к исполняемому файлу. Если команда
`docker-compose` доступна в терминале, подойдёт `export LAB_COMPOSE="$(command -v docker-compose)"`.
Перед первым запуском соберите образ командой `./sim-mac build`.

## Сцены

В команде `docker compose up team` замените `team` на нужное имя.
Без имени `docker compose up` запускает сервис `sim` с дроном X4.
Для остановки этого сервиса достаточно `docker compose down`.

| Сервис | Что откроется |
| --- | --- |
| `team` | Andino, Leo Rover, ROSbot XL, X3 и X4 на одной площадке |
| `x4`, `x3` | Выбранный дрон на ровной площадке |
| `drone` | X3 и X4 из [примера Gazebo](https://github.com/gazebosim/gz-sim/blob/ign-gazebo6/examples/worlds/multicopter_velocity_control.sdf) |
| `drone-valley` | X4 в долине с холмами, ангарами и тремя воротами |
| `aerostack` | Квадрокоптер `drone0` с Aerostack2 1.1.3 в долине |
| `andino` | Andino в офисе |
| `leo` | Leo Rover на площадке `leo_empty` |
| `rosbot`, `rosbot-xl` | ROSbot или ROSbot XL на складе |

Для тренировки запустите `docker compose up drone-valley`.
В [долине](worlds/valley.py) летите вдоль полосы к площадке с отметкой H.
Высота центра первых ворот — 3 м, вторых — 5 м, третьих — 4 м.
Показание «Высота» — координата Z в мире. На склонах расстояние до земли будет другим.

## Управление в браузере

В режиме **Сцена** щёлкните в окне Gazebo, чтобы передать ему клавиатуру и мышь.
В сценах с X3 и X4 переключитесь в режим **Полёт**. Мышью по-прежнему можно
двигать камеру. Для движения удерживайте клавиши или экранные кнопки.

| Клавиши | Действие |
| --- | --- |
| `R` / `F` | Набрать высоту / снизиться |
| `W` / `S` | Вперёд / назад |
| `A` / `D` | Смещаться влево / вправо |
| `Q` / `E` | Поворачивать влево / вправо |
| Пробел или **Стоп** | Обнулить скорость и зависнуть |

При смене дрона или потере фокуса браузер сбрасывает команды. Если команды
перестали поступать, сервер через 0,4 с обнулит скорость. Одновременно управлять
полётом из браузера может один пользователь.

## Команды sim.py

Для [sim.py](sim.py) нужен Python 3 на компьютере. Если на Windows
используете Python Launcher, замените `python3` на `py -3`.
Остановите предыдущую сцену перед новым запуском.

```sh
python3 sim.py doctor
python3 sim.py run leo --world mars
```

`doctor` показывает платформу и версию Compose, проверяет конфигурацию
и доступ к Docker. Вторая команда запускает в фоне сервис `sim` с Leo Rover
на полигоне Marsyard и печатает адрес веб-панели. Если модели не появились,
посмотрите журнал командой `python3 sim.py logs`.

Для сцены с манипулятором запустите `python3 sim.py run rosbot-xl --arm`.
Параметр `--arm` также доступен для `team`.

Остальные команды выполняйте по одной для уже запущенной сцены.
Перед демонстрацией или тестом завершите ручное управление.

| Команда | Что произойдёт |
| --- | --- |
| `python3 sim.py teleop leo` | Управление Leo Rover с клавиатуры в терминале |
| `python3 sim.py demo team` | В сцене `team` пять роботов повторяют маршруты до `Ctrl+C`. Дроны останутся в воздухе |
| `python3 sim.py demo aerostack` | В сцене `aerostack` дрон взлетит, долетит до заданной точки, вернётся и сядет |
| `python3 sim.py test` | Проверит движение и остановку роботов по одометрии. Для `aerostack` выполнит полётную миссию |
| `python3 sim.py bench` | За 10 с измерит отношение времени симуляции к реальному. При наличии данных cgroup покажет загрузку процессора и расход памяти контейнера |
| `python3 sim.py shell` | Откроет Bash с настроенным окружением ROS 2 |
| `python3 sim.py stop` | Остановит и удалит контейнеры проекта |

Для замера с `bench` снимите симуляцию с паузы. Коэффициент 1 означает
работу в реальном времени. Сравнивайте одну сцену при одинаковых настройках
графики и ресурсах Docker.

## Управление через ROS 2

После `docker compose up team` откройте второй терминал в каталоге проекта
и войдите в контейнер командой `docker compose --profile scenes exec team bash`.
Внутри контейнера загрузите окружение ROS 2, проверьте координаты X4 и запустите
[управление Leo Rover с клавиатуры](https://github.com/ros2/teleop_twist_keyboard).

```bash
source /lab/docker/env.sh
ros2 topic echo --once /x4/odom
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args --remap cmd_vel:=/leo1/cmd_vel
```

В английской раскладке нажмите `i` для движения вперёд и `k` для остановки.
Для выхода нажмите `Ctrl+C`. Для Andino замените `/leo1/cmd_vel` на
`/andino1/cmd_vel`, для ROSbot XL укажите `/cmd_vel`.

Для X4 используйте `/x4/enable` (включение контроллера), `/x4/cmd_vel`
(команда скорости) и `/x4/odom` (одометрия). У X3 префикс `/x3`.
Если отправляете команды напрямую через ROS 2, в конце передайте нулевую
скорость. Автоматическая остановка через 0,4 с действует только для браузера.

## Режимы запуска

- **Браузер** (`web`, по умолчанию). Без `--gpu` графику рассчитывает процессор.
  Если сцена тормозит, скопируйте [.env.example](.env.example) в `.env`,
  задайте `QUALITY=lite` и перезапустите сцену. Разрешение снизится
  с 1440 × 900 до 1024 × 640. Если порт занят, задайте в том же файле
  другой `WEB_PORT` и укажите его в адресе страницы.
- **Отдельное окно** (`native`). Для Linux с X11 или
  [WSLg](https://learn.microsoft.com/en-us/windows/wsl/tutorials/gui-apps)
  нужен доступ к сокету `/tmp/.X11-unix`, переменная `DISPLAY` и, если
  сервер требует авторизацию, путь к файлу в `XAUTHORITY`.
  Из терминала Linux выполните `python3 sim.py run x4 --gui native`.
- **Без окна** (`headless`). Для автоматических проверок запустите
  `python3 sim.py run x4 --gui headless`.

В режимах `native` и `headless` скрипт `sim.py` отключает веб-панель
и [не публикует её порт](compose.no-web.yaml). Для этого нужна версия
Compose с поддержкой [`!reset`](https://docs.docker.com/reference/compose-file/merge/).

На полном образе для ARM64 в виртуальной машине с Fedora прошли проверки
сцен `andino`, `leo`, `rosbot`, `rosbot-xl` и `team` в режиме `headless`.
На Mac с виртуальной машиной Podman проверили управление X4 в долине через Chrome.

### Ускорение графики на NVIDIA

На Windows параметр `--gpu` доступен в режимах `web`, `native` и `headless`.
Нужны [Docker Desktop с WSL 2](https://docs.docker.com/desktop/features/gpu/),
актуальное ядро WSL и драйвер NVIDIA для Windows с поддержкой WSL 2.
Из PowerShell запустите X4 в долине и откройте в браузере адрес из терминала.

```powershell
python sim.py run x4 --world drone_valley --quality lite --gpu
```

Для общей сцены используйте `python sim.py run team --quality lite --gpu`.
Чтобы открыть Gazebo в отдельном окне, выполните в терминале WSL с WSLg
`python3 sim.py run x4 --world drone_valley --gui native --gpu`.

[Compose](compose.wsl-gpu.yaml) передаёт контейнеру устройство `/dev/dxg`
и библиотеки из `/usr/lib/wsl`. Gazebo использует OGRE 1, а Mesa
[выбирает NVIDIA для D3D12](https://github.com/microsoft/wslg/wiki/GPU-selection-in-WSLg).
На GeForce RTX 3050 Ti браузерный тест X4 прошёл. Вывод `glxinfo`
и журнал `ogre.log` подтвердили, что Gazebo использовал видеокарту.

Если ускорение недоступно, выполните в PowerShell `python sim.py stop`
и повторите запуск без `--gpu`. В браузере включится программный рендеринг.

На Linux вне WSL параметр `--gpu` работает только с `--gui native` или
`--gui headless` и требует [доступа к NVIDIA из Docker](https://docs.docker.com/compose/how-tos/gpu-support/).
На macOS запускайте сцены без `--gpu`.

## Подключение с другого компьютера

У веб-панели нет пароля. Любой, кто получит доступ к порту, сможет управлять
симулятором. Оставьте привязку к `127.0.0.1` и не открывайте порты в сеть.

Для доступа с Mac к сцене в режиме `web` на Windows нужен работающий
SSH-сервер на Windows. Если на Mac настроен SSH-псевдоним `windows-lan`,
откройте туннель с локального порта 6081 на порт 6080 компьютера с Windows.
Если меняли `WEB_PORT`, замените 6080 в команде.

```sh
ssh -N -L 127.0.0.1:6081:127.0.0.1:6080 windows-lan
```

Откройте [http://127.0.0.1:6081](http://127.0.0.1:6081) на Mac.
Чтобы закрыть туннель, нажмите `Ctrl+C` в терминале с SSH. Сцена продолжит
работать на Windows.
