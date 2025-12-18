import os
import random
import subprocess
import configparser

# Загружаем конфигурационный файл
# config = configparser.ConfigParser()
# with open('configs/config.ini', encoding='utf-8') as f:
#     config.read_file(f)

# Папки с видео и футажами
video_folder = 'input_video/'
footage_folder = 'footages/'
output_folder = 'output_video/'

# Создаем выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Получаем списки видео и футажей
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]
footage_files = [f for f in os.listdir(footage_folder) if f.endswith(('.mp4', '.mov'))]

# Проверяем, что есть видео и футажи
if not video_files:
    print("В папке с видео нет файлов.")
    exit(1)

if not footage_files:
    print("В папке с футажами нет файлов.")
    exit(1)

# Обрабатываем каждое видео
for video in video_files:
    video_path = os.path.join(video_folder, video)

    # Получаем длительность видео с помощью ffprobe
    video_duration_cmd = [
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', video_path
    ]

    video_duration_output = subprocess.run(video_duration_cmd, capture_output=True, text=True)

    # Проверяем вывод и выводим ошибку, если есть
    if video_duration_output.returncode != 0:
        print(f"Ошибка при получении длительности видео '{video}': {video_duration_output.stderr}")
        continue

    video_duration = video_duration_output.stdout.strip()

    if not video_duration:  # Проверяем, пуст ли вывод
        print(f"Не удалось получить длительность видео '{video}'.")
        continue

    # Преобразуем строку в float
    video_duration = float(video_duration)

    # Случайно выбираем футаж
    footage = random.choice(footage_files)
    footage_path = os.path.join(footage_folder, footage)

    # Получаем длительность футажа с помощью ffprobe
    footage_duration_cmd = [
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', footage_path
    ]

    footage_duration_output = subprocess.run(footage_duration_cmd, capture_output=True, text=True)

    # Проверяем вывод и выводим ошибку, если есть
    if footage_duration_output.returncode != 0:
        print(f"Ошибка при получении длительности футажа '{footage}': {footage_duration_output.stderr}")
        continue

    footage_duration = footage_duration_output.stdout.strip()

    if not footage_duration:  # Проверяем, пуст ли вывод
        print(f"Не удалось получить длительность футажа '{footage}'.")
        continue

    # Преобразуем строку в float
    footage_duration = float(footage_duration)

    # Если футаж короче видео, зацикливаем его
    if footage_duration < video_duration:
        loop_count = int(video_duration // footage_duration) + 1  # Считаем, сколько раз нужно зациклить
        # Формируем команду для наложения футажей с удалением черного фона и обрезкой по длительности
        command = [
            'ffmpeg', '-stream_loop', str(loop_count), '-i', footage_path,
            '-i', video_path,
            '-filter_complex',
            f"[0:v]colorkey=0x000000:0.3:0.1,format=yuva420p[a];[a]trim=duration={video_duration}[a_trim];[1:v][a_trim]overlay=W-w:0",
            '-t', str(video_duration),  # Установка длительности
            '-c:a', 'copy', os.path.join(output_folder, f'output_{video}')
        ]
    else:
        # Формируем команду для наложения футажей
        command = [
            'ffmpeg', '-i', video_path, '-i', footage_path,
            '-filter_complex',
            f"[1:v]colorkey=0x000000:0.3:0.1,format=yuva420p[a];[a]trim=duration={video_duration}[a_trim];[0:v][a_trim]overlay=W-w:0",
            '-t', str(video_duration),  # Установка длительности
            '-c:a', 'copy', os.path.join(output_folder, f'output_{video}')
        ]

    # Вывод команды для отладки
    print(f"Запуск команды: {' '.join(command)}")

    # Запускаем команду
    try:
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Добавлен футаж '{footage}' к видео '{video}'.")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при обработке '{video}': {e}")
        print(e.stdout.decode())
        print(e.stderr.decode())

print("Обработка завершена.")
