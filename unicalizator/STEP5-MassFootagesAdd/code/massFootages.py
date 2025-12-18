import os
import random
import subprocess
import configparser
import argparse
import shutil
from pathlib import Path
import logging
import json




# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))


# Чтение конфигурации из файла config.ini
config = configparser.ConfigParser()
with open(os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

delete_color = config['Settings']['delete_color']


def _find_tool(cmd: str) -> str:
    p = shutil.which(cmd)
    if p:
        return p
    # Homebrew typical paths
    for c in (f"/opt/homebrew/bin/{cmd}", f"/usr/local/bin/{cmd}"):
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return cmd  # fallback

# Resolve ffmpeg/ffprobe
ffmpeg_path = _find_tool('ffmpeg')
ffprobe_path = _find_tool('ffprobe')



parser = argparse.ArgumentParser()
parser.add_argument('--video', help='Path to input video')
parser.add_argument('--footage', help='Path to overlay footage video')
parser.add_argument('--output_dir', help='Directory to write output video')
args, _ = parser.parse_known_args()

# Папки с видео и футажами (defaults)
video_folder = os.path.join(script_dir, '../input_video/')
footage_folder = os.path.join(script_dir,  '../footages/')
output_folder = os.path.join(script_dir, '../output_video/')
if args.output_dir:
    output_folder = args.output_dir

# Создаем выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Logging setup (JSON Lines in output dir)
logger = logging.getLogger("footages")
logger.setLevel(logging.INFO)
log_file = os.path.join(output_folder, "footages_process_log.jsonl")
_fh = logging.FileHandler(log_file, encoding="utf-8")
_fh.setLevel(logging.INFO)
_fh.setFormatter(logging.Formatter('%(message)s'))
if not any(isinstance(h, logging.FileHandler) and getattr(h, 'baseFilename', None) == _fh.baseFilename for h in logger.handlers):
    logger.addHandler(_fh)

single_mode = bool(args.video and args.footage)

def run_pair(video_path: str, footage_path: str, output_dir: str):
    os.makedirs(output_dir, exist_ok=True)
    # Получаем длительность видео с помощью ffprobe
    video_duration_cmd = [
        ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', video_path
    ]
    video_duration_output = subprocess.run(video_duration_cmd, capture_output=True, text=True)
    if video_duration_output.returncode != 0:
        raise RuntimeError(f"Ошибка при получении длительности видео '{video_path}': {video_duration_output.stderr}")
    video_duration = video_duration_output.stdout.strip()
    if not video_duration:
        raise RuntimeError(f"Не удалось получить длительность видео '{video_path}'.")
    video_duration = float(video_duration)

    # Получаем длительность футажа
    footage_duration_cmd = [
        ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', footage_path
    ]
    footage_duration_output = subprocess.run(footage_duration_cmd, capture_output=True, text=True)
    if footage_duration_output.returncode != 0:
        raise RuntimeError(f"Ошибка при получении длительности футажа '{footage_path}': {footage_duration_output.stderr}")
    footage_duration = footage_duration_output.stdout.strip()
    if not footage_duration:
        raise RuntimeError(f"Не удалось получить длительность футажа '{footage_path}'.")
    footage_duration = float(footage_duration)

    base_name = os.path.basename(video_path)
    output_path = os.path.join(output_dir, f'output_{base_name}')

    # Detect if main video has audio stream
    audio_probe_cmd = [
        ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index',
        '-of', 'csv=p=0', video_path
    ]
    audio_probe = subprocess.run(audio_probe_cmd, capture_output=True, text=True)
    has_audio = bool(audio_probe.stdout.strip())

    if footage_duration < video_duration:
        loop_count = int(video_duration // footage_duration) + 1
        # Inputs: 0=footage (looped), 1=video (base)
        filter_chain = (
            f"[0:v][1:v]scale2ref[fg][bg];"
            f"[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];"
            f"[a]trim=duration={video_duration}[a_trim];"
            f"[bg][a_trim]overlay=W-w:0"
        )
        command = [
            ffmpeg_path, '-stream_loop', str(loop_count), '-i', footage_path,
            '-i', video_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        if has_audio:
            command += ['-map', '1:a', '-c:a', 'copy']
        command += [output_path]
    else:
        # Inputs: 0=video (base), 1=footage
        filter_chain = (
            f"[1:v][0:v]scale2ref[fg][bg];"
            f"[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];"
            f"[a]trim=duration={video_duration}[a_trim];"
            f"[bg][a_trim]overlay=W-w:0"
        )
        command = [
            ffmpeg_path, '-i', video_path, '-i', footage_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        if has_audio:
            command += ['-c:a', 'copy']
        command += [output_path]
    report = {
        "video": video_path,
        "footage": footage_path,
        "output": output_path,
        "video_duration": video_duration,
        "footage_duration": footage_duration,
        "has_audio": has_audio,
        "loop_count": int(video_duration // footage_duration) + 1 if footage_duration < video_duration else 0,
        "delete_color": delete_color,
        "command": ' '.join(command)
    }
    try:
        logger.info(json.dumps(report, ensure_ascii=False))
    except Exception:
        pass
    print(f"Запуск команды: {' '.join(command)}")
    subprocess.run(command, check=True)
    return output_path

if single_mode:
    out = run_pair(args.video, args.footage, output_folder)
    print(out)
    raise SystemExit(0)

# Получаем списки видео и футажей (batch mode)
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
        # Формируем команду для наложения футажей (batch branch kept legacy)
        command = [
            ffmpeg_path, '-stream_loop', str(loop_count), '-i', footage_path,
            '-i', video_path,
            '-filter_complex',
            f"[0:v][1:v]scale2ref[fg][bg];[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];[a]trim=duration={video_duration}[a_trim];[bg][a_trim]overlay=W-w:0",
            '-t', str(video_duration)
        ]
        # Audio conditional map
        audio_probe_cmd = [ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', video_path]
        audio_probe = subprocess.run(audio_probe_cmd, capture_output=True, text=True)
        if bool(audio_probe.stdout.strip()):
            command += ['-map', '1:a', '-c:a', 'copy']
        command += [os.path.join(output_folder, f'output_{video}')]
    else:
        # Формируем команду для наложения футажей
        command = [
            ffmpeg_path, '-i', video_path, '-i', footage_path,
            '-filter_complex',
            f"[1:v][0:v]scale2ref[fg][bg];[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];[a]trim=duration={video_duration}[a_trim];[bg][a_trim]overlay=W-w:0",
            '-t', str(video_duration)
        ]
        # Audio conditional copy
        audio_probe_cmd = [ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', video_path]
        audio_probe = subprocess.run(audio_probe_cmd, capture_output=True, text=True)
        if bool(audio_probe.stdout.strip()):
            command += ['-c:a', 'copy']
        command += [os.path.join(output_folder, f'output_{video}')]

    # Вывод команды для отладки
    # Log batch command
    try:
        logger.info(json.dumps({
            "video": video_path,
            "footage": footage_path,
            "output": os.path.join(output_folder, f'output_{video}'),
            "video_duration": video_duration,
            "footage_duration": footage_duration,
            "delete_color": delete_color,
            "command": ' '.join(command)
        }, ensure_ascii=False))
    except Exception:
        pass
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
