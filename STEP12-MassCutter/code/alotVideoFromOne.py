import os
import subprocess
import configparser
from math import ceil

# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')

# Чтение конфигурации из файла config.ini
config = configparser.ConfigParser()
with open(os.path.join(script_dir, '../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Получаем значение интервала нарезки (в секундах) из конфигурации
split_interval = config.getint('settings', 'split_interval')

# Папка с видео
video_folder = os.path.join(script_dir, '../input/')
output_folder = os.path.join(script_dir, '../output/')

# Создаем выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Получаем список всех видеофайлов в папке
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]

# Проверяем, что в папке есть видеофайлы
if not video_files:
    print("В папке с видео нет файлов.")
    exit(1)

# Функция для получения длительности видео
def get_video_duration(video_path):
    command = [
        ffprobe_path, '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', video_path
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return float(result.stdout.strip())

# Обрабатываем каждое видео
for video in video_files:
    video_path = os.path.join(video_folder, video)
    
    # Получаем длительность видео
    video_duration = get_video_duration(video_path)
    
    # Рассчитываем количество частей, на которое нужно разделить видео
    num_parts = ceil(video_duration / split_interval)

    # Разделяем видео на части
    for i in range(num_parts):
        start_time = i * split_interval
        output_file = os.path.join(output_folder, f"{video}_part{i+1}.mp4")

        # Команда для нарезки видео
        command = [
            ffmpeg_path, '-i', video_path, '-ss', str(start_time), '-t', str(split_interval),
            '-c:v', 'libx264', '-c:a', 'aac', '-strict', 'experimental', output_file
        ]

        try:
            # Запуск команды для нарезки видео
            print(f"Запуск команды для нарезки: {' '.join(command)}")
            subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            print(f"Часть видео '{video}' сохранена в '{output_file}'.")

        except subprocess.CalledProcessError as e:
            print(f"Ошибка при обработке видео '{video}' на части {i+1}: {e}")
            print(e.stdout.decode())
            print(e.stderr.decode())

print("Обработка завершена.")
