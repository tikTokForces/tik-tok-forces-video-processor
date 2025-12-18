import os
import random
import subprocess
import argparse
import shutil


# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

def _find_tool(cmd: str) -> str:
    p = shutil.which(cmd)
    if p:
        return p
    for c in (f"/opt/homebrew/bin/{cmd}", f"/usr/local/bin/{cmd}"):
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return cmd

# Папки с видео и музыкой (defaults)
video_folder = os.path.join(script_dir,'../input_video/')
music_folder = os.path.join(script_dir,'../input_music/')
output_folder = os.path.join(script_dir,'../output_video/')



# Указываем пути к ffmpeg и ffprobe (macOS/Linux/Windows поддержка)
ffmpeg_path = _find_tool('ffmpeg')
ffprobe_path = _find_tool('ffprobe')




parser = argparse.ArgumentParser()
parser.add_argument('--video', help='Path to input video')
parser.add_argument('--music', help='Path to input music')
parser.add_argument('--output_dir', help='Directory to write output video')
parser.add_argument('--delete_video_audio', help='If true, replace video audio with music only; if false, mix both', default='true')
parser.add_argument('--music_volume', help='Volume level for music (0.0-2.0, default 1.0)', default='1.0')
args, _ = parser.parse_known_args()

if args.output_dir:
    output_folder = args.output_dir

def _ensure_dir_writable(dir_path: str, default_dir: str) -> str:
    try:
        os.makedirs(dir_path, exist_ok=True)
        return dir_path
    except OSError:
        # Fallback to default inside project if provided path is not writable
        os.makedirs(default_dir, exist_ok=True)
        return default_dir

output_folder = _ensure_dir_writable(output_folder, os.path.join(script_dir, '../output_video/'))

single_mode = bool(args.video and args.music)

def _to_bool(val: str) -> bool:
    return str(val).strip().lower() in ("1", "true", "yes", "y")

def run_pair(video_path: str, music_path: str, output_dir: str, delete_video_audio: bool, music_volume: float = 1.0):
    output_dir = _ensure_dir_writable(output_dir, os.path.join(script_dir, '../output_video/'))
    # Указываем выходной файл
    base_name = os.path.basename(video_path)
    output_video_path = os.path.join(output_dir, f'output_{base_name}')
    # Команда для добавления музыки к видео
    if delete_video_audio:
        # Заменяем аудио оригинала на музыку
        command = [
            ffmpeg_path, '-i', video_path, '-i', music_path,
            '-filter_complex', f'[1:a]volume={music_volume}[music_vol]',
            '-c:v', 'copy', '-c:a', 'aac', '-shortest',
            '-map', '0:v:0', '-map', '[music_vol]',
            output_video_path
        ]
    else:
        # Смешиваем оригинальное аудио с музыкой
        command = [
            ffmpeg_path, '-i', video_path, '-i', music_path,
            '-filter_complex', f'[1:a]volume={music_volume}[music_vol];[0:a][music_vol]amix=inputs=2:duration=shortest:dropout_transition=2[aout]',
            '-map', '0:v:0', '-map', '[aout]',
            '-c:v', 'copy', '-c:a', 'aac', '-shortest',
            output_video_path
        ]
    print(f"Запуск команды: {' '.join(command)}")
    subprocess.run(command, check=True)
    return output_video_path

if single_mode:
    out = run_pair(args.video, args.music, output_folder, _to_bool(args.delete_video_audio), float(args.music_volume))
    print(out)
    raise SystemExit(0)

# Получаем списки видео и музыки (batch)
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
    
    # Команда для добавления музыки к видео (batch mode)
    music_vol = float(args.music_volume)
    if _to_bool(args.delete_video_audio):
        command = [
            ffmpeg_path, '-i', video_path, '-i', music_path,
            '-filter_complex', f'[1:a]volume={music_vol}[music_vol]',
            '-c:v', 'copy', '-c:a', 'aac', '-shortest', 
            '-map', '0:v:0', '-map', '[music_vol]',
            output_video_path
        ]
    else:
        command = [
            ffmpeg_path, '-i', video_path, '-i', music_path,
            '-filter_complex', f'[1:a]volume={music_vol}[music_vol];[0:a][music_vol]amix=inputs=2:duration=shortest:dropout_transition=2[aout]',
            '-map', '0:v:0', '-map', '[aout]',
            '-c:v', 'copy', '-c:a', 'aac', '-shortest',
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
