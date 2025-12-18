import os
import random
import subprocess
import configparser
import argparse




# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))


# Чтение конфигурации из файла config.ini
config = configparser.ConfigParser()
with open(os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

delete_color = config['Settings']['delete_color']

parser = argparse.ArgumentParser()
parser.add_argument('--video', help='Path to input video')
parser.add_argument('--footage', help='Path to overlay footage')
parser.add_argument('--output_dir', help='Directory to write output video')
parser.add_argument('--opacity', help='Overlay opacity (0.0-1.0, default 1.0)', default=None)
args, _ = parser.parse_known_args()

opacity_value = 1.0
if args.opacity is not None:
    try:
        opacity_value = float(args.opacity)
    except ValueError:
        opacity_value = 1.0
opacity_value = max(0.0, min(opacity_value, 1.0))
opacity_str = f"{opacity_value:.3f}"


# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')



# Папки с видео и футажами
video_folder = os.path.join(script_dir, '../input_video/')
footage_folder = os.path.join(script_dir, '../footages/')
output_base_folder = os.path.join(script_dir, '../output_video/')

if args.video:
    video_path_arg = os.path.abspath(args.video)
    video_folder = os.path.dirname(video_path_arg)
    single_video_files = [os.path.basename(video_path_arg)]
else:
    single_video_files = None

if args.footage:
    footage_path_arg = os.path.abspath(args.footage)
    footage_folder = os.path.dirname(footage_path_arg)
    single_footage_files = [os.path.basename(footage_path_arg)]
else:
    single_footage_files = None

output_folder = args.output_dir if args.output_dir else output_base_folder

# Создаем выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Получаем списки видео и футажей
if single_video_files is not None:
    video_files = single_video_files
else:
    video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]

if single_footage_files is not None:
    footage_files = single_footage_files
else:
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
    if single_footage_files is not None:
        footage = single_footage_files[0]
    else:
        footage = random.choice(footage_files)
    footage_path = os.path.join(footage_folder, footage)

    # Получаем длительность футажа с помощью ffprobe
    footage_duration_cmd = [
        ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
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
            ffmpeg_path, '-stream_loop', str(loop_count), '-i', footage_path,
            '-i', video_path,
            '-filter_complex',
            f"[0:v]colorkey={delete_color}:0.3:0.1,format=yuva420p,colorchannelmixer=aa={opacity_str}[a];[a]trim=duration={video_duration}[a_trim];[1:v][a_trim]overlay=W-w:0",
            '-t', str(video_duration),  # Установка длительности
            '-map', '1:a',  # Используем только аудиодорожку из основного видео
            '-c:a', 'copy', os.path.join(output_folder, f'output_{video}')
        ]
    else:
        # Формируем команду для наложения футажей
        command = [
            ffmpeg_path, '-i', video_path, '-i', footage_path,
            '-filter_complex',
            f"[1:v]colorkey={delete_color}:0.3:0.1,format=yuva420p,colorchannelmixer=aa={opacity_str}[a];[a]trim=duration={video_duration}[a_trim];[0:v][a_trim]overlay=W-w:0",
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
