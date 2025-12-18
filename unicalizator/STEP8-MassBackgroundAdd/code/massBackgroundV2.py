import os
import subprocess
import random
import configparser
import re

# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Загружаем конфигурации
config = configparser.ConfigParser()
with open(os.path.join(script_dir , '../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')


# Папка с видеофайлами и фоновыми изображениями
input_dir = os.path.join(script_dir, '../input_video/')
backgrounds_dir = os.path.join(script_dir, '../backgrounds/')
output_dir =os.path.join(script_dir, '../output_video/')


background_width = int(config['video_settings']['background_width'])
background_height = int(config['video_settings']['background_height'])
crop_factor = float(config['video_settings']['crop_factor'])


# Создаем выходную папку, если она не существует
os.makedirs(output_dir, exist_ok=True)

# Функция для получения случайного фона
def get_random_background():
    backgrounds = [f for f in os.listdir(backgrounds_dir) if f.endswith(('.jpg', '.png', '.mp4'))]
    return os.path.join(backgrounds_dir, random.choice(backgrounds))

# Функция для обработки видео
def process_video(input_file, output_file, background_file):
    # Получаем длительность видео
    command_get_duration = [
        ffprobe_path, '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=duration', '-of', 'csv=p=0', input_file
    ]
    result = subprocess.run(command_get_duration, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        video_duration = float(result.stdout.decode().strip())
    except ValueError:
        print(f"Ошибка при получении длительности видео '{input_file}'. Получено: {result.stderr.decode()}")
        return

    # Команда для обработки видео с добавлением фона, обрезкой фона по длине видео
    command = [
        ffmpeg_path,
        '-i', input_file,
        '-i', background_file,
        '-filter_complex', (
            f"[1:v]scale={background_width}:{background_height},trim=duration={video_duration},setsar=1[bg];"
            f"[0:v]crop=iw*{crop_factor}:ih*{crop_factor},setsar=1[vid];"
            f"[bg][vid]overlay=(W-w)/2:(H-h)/2"
        ),
        '-c:v', config['video_settings']['codec'],
        '-preset', config['video_settings']['preset'],
        '-crf', config['video_settings']['crf'],
        '-movflags', '+faststart',  # Улучшение совместимости
        output_file
    ]

    # Выполнение команды и получение логов
    result = subprocess.run(command, stderr=subprocess.PIPE, stdout=subprocess.PIPE)

    # Проверка на ошибки
    if result.returncode != 0:
        print("Ошибка при обработке файла:", input_file)
        print("Ошибка:", result.stderr.decode())

# Цикл по всем видеофайлам в директории
for filename in os.listdir(input_dir):
    if filename.endswith(('.mp4', '.mov', '.avi')):  # Поддерживаемые форматы
        input_file = os.path.join(input_dir, filename)
        output_file = os.path.join(output_dir, f'processed_{filename}')
        background_file = get_random_background()  # Получаем случайный фон

        # Обработка видео
        process_video(input_file, output_file, background_file)
        print(f'Обработано: {filename} с фоном {background_file}')

print('Все файлы обработаны и сохранены в', output_dir)
