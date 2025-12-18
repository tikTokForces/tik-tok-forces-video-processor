import os
import random
import subprocess
import configparser



# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))



# Чтение конфигурации из файла config.ini
config = configparser.ConfigParser()
with open(os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

delete_color = config['Settings']['delete_color']


# Папки с видео и футажами
video_folder = os.path.join(script_dir,'../input_video/')
footage_folder = os.path.join(script_dir,'../footages_texts/')
output_folder = os.path.join(script_dir,'../output_video/')



# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')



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
        ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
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

    # Указываем выходной файл
    output_video_path = os.path.join(output_folder, f'output_{video}')

    # Формируем команду для наложения футажей с удалением черного фона и обрезкой по длительности
    command = [
        ffmpeg_path, '-i', video_path, '-i', footage_path,
        '-filter_complex',
        f"[1:v]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];[a]trim=duration={video_duration}[a_trim];[0:v][a_trim]overlay=W-w:0",
        '-t', str(video_duration),  # Установка длительности
        '-c:a', 'copy', output_video_path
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
