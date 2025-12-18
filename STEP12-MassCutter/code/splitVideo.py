import os
import subprocess
import configparser

# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')

# Чтение конфигурации из файла config.ini
config = configparser.ConfigParser()
with open(os.path.join(script_dir, '../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Получаем значение времени раздела (в секундах) из конфигурации
split_time = config.getint('settings', 'split_time')

# Папка с видео
video_folder = os.path.join(script_dir, '../input/')
first_part_folder = os.path.join(script_dir, '../FirstPart/')
second_part_folder = os.path.join(script_dir, '../SecondPart/')

# Создаем выходные папки, если они не существуют
os.makedirs(first_part_folder, exist_ok=True)
os.makedirs(second_part_folder, exist_ok=True)

# Получаем список всех видеофайлов в папке
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]

# Проверяем, что в папке есть видеофайлы
if not video_files:
    print("В папке с видео нет файлов.")
    exit(1)

# Обрабатываем каждое видео
for video in video_files:
    video_path = os.path.join(video_folder, video)
    
    # Указываем пути для первой и второй части
    first_part_path = os.path.join(first_part_folder, f'first_{video}')
    second_part_path = os.path.join(second_part_folder, f'second_{video}')
    
    # Команда для извлечения первой части видео (до split_time)
    command_first_part = [
        ffmpeg_path, '-i', video_path, '-t', str(split_time),  # '-t' — это длительность до split_time
        '-c:v', 'libx264', '-c:a', 'aac', '-strict', 'experimental',  # Перекодирование видео и аудио
        first_part_path
    ]
    
    # Команда для извлечения второй части видео (с split_time до конца)
    command_second_part = [
        ffmpeg_path, '-i', video_path, '-ss', str(split_time),  # '-ss' — это начальная метка времени для второй части
        '-c:v', 'libx264', '-c:a', 'aac', '-strict', 'experimental',  # Перекодирование видео и аудио
        second_part_path
    ]
    
    # Запуск команд для первой и второй части
    try:
        # Обрабатываем первую часть
        print(f"Запуск команды для первой части: {' '.join(command_first_part)}")
        subprocess.run(command_first_part, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Первая часть видео '{video}' сохранена в '{first_part_path}'.")

        # Обрабатываем вторую часть
        print(f"Запуск команды для второй части: {' '.join(command_second_part)}")
        subprocess.run(command_second_part, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Вторая часть видео '{video}' сохранена в '{second_part_path}'.")
    
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при обработке видео '{video}': {e}")
        print(e.stdout.decode())
        print(e.stderr.decode())

print("Обработка завершена.")
