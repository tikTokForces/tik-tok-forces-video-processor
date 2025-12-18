import os
import random
import subprocess
import configparser



# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')



# Чтение конфигурации из файла config.ini
config = configparser.ConfigParser()
with open(os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Папки с видео и музыкой
video_folder = os.path.join(script_dir,'../input_video')
music_folder = os.path.join(script_dir,'../input_music')
output_folder = os.path.join(script_dir,'../output_video')


music_volume = float(config['Settings']['music_volume'])

# Создаем выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Получаем списки видео и музыки
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]
music_files = [f for f in os.listdir(music_folder) if f.endswith(('.mp3', '.wav'))]

# Проверяем, что есть видео и музыка
if not video_files or not music_files:
    print("В папке с видео или музыкой нет файлов.")
    exit(1)

# Обрабатываем каждое видео
for video in video_files:
    video_path = os.path.join(video_folder, video)
    # Случайно выбираем музыкальный файл
    music = random.choice(music_files)
    music_path = os.path.join(music_folder, music)
    
    # Указываем выходной файл
    output_video_path = os.path.join(output_folder, f'output_{video}')
    
    # Команда для добавления музыки к видео
    command = [
        ffmpeg_path , '-i', video_path, '-i', music_path,
        '-filter_complex', f"[1:a]volume={music_volume}[music];[0:a][music]amix=inputs=2:duration=first:dropout_transition=3",
        '-c:v', 'copy', '-shortest',
        output_video_path
    ]
    
    # Вывод команды для отладки
    print(f"Запуск команды: {' '.join(command)}")

    # Запускаем команду
    try:
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Добавлена музыка '{music}' к видео '{video}'.")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при обработке '{video}': {e}")
        print(e.stdout.decode())
        print(e.stderr.decode())

print("Обработка завершена.")
