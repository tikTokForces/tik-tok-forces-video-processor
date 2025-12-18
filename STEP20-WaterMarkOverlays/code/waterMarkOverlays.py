import os
import random
import subprocess
import configparser
import argparse
import shutil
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
    for c in (f"/opt/homebrew/bin/{cmd}", f"/usr/local/bin/{cmd}"):
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return cmd

# Resolve ffmpeg/ffprobe
ffmpeg_path = _find_tool('ffmpeg')
ffprobe_path = _find_tool('ffprobe')



parser = argparse.ArgumentParser()
parser.add_argument('--video', help='Path to input video')
parser.add_argument('--watermark', help='Path to watermark overlay video')
parser.add_argument('--output_dir', help='Directory to write output video')
parser.add_argument('--size', help='Watermark size as fraction of video (0.0-1.0, default 1.0)', default='1.0')
parser.add_argument('--position', help='Position: top-left, top-right, bottom-left, bottom-right, center (default: top-right)', default='top-right')
parser.add_argument('--opacity', help='Watermark opacity (0.0-1.0, default 1.0)', default='1.0')
parser.add_argument('--delete_watermark_audio', help='If true, only keep base video audio; if false, mix both (default: true)', default='true')
args, _ = parser.parse_known_args()

# Папки с видео и футажами (defaults)
video_folder = os.path.join(script_dir, '../input_video/')
watermark_folder = os.path.join(script_dir, '../footages/')
output_folder = os.path.join(script_dir, '../output_video/')
if args.output_dir:
    output_folder = args.output_dir

os.makedirs(output_folder, exist_ok=True)

# Logging setup
logger = logging.getLogger("watermark")
logger.setLevel(logging.INFO)
log_file = os.path.join(output_folder, "watermark_process_log.jsonl")
_fh = logging.FileHandler(log_file, encoding="utf-8")
_fh.setLevel(logging.INFO)
_fh.setFormatter(logging.Formatter('%(message)s'))
if not any(isinstance(h, logging.FileHandler) and getattr(h, 'baseFilename', None) == _fh.baseFilename for h in logger.handlers):
    logger.addHandler(_fh)

single_mode = bool(args.video and args.watermark)

def _get_position_overlay(position: str) -> str:
    """Return ffmpeg overlay position expression based on position name."""
    positions = {
        'top-left': '0:0',
        'top-right': 'W-w:0',
        'bottom-left': '0:H-h',
        'bottom-right': 'W-w:H-h',
        'center': '(W-w)/2:(H-h)/2'
    }
    return positions.get(position.lower(), 'W-w:0')

def _to_bool(val: str) -> bool:
    return str(val).strip().lower() in ("1", "true", "yes", "y")

def run_pair(video_path: str, watermark_path: str, output_dir: str, size: float = 1.0, position: str = 'top-right', opacity: float = 1.0, delete_watermark_audio: bool = True):
    os.makedirs(output_dir, exist_ok=True)
    # Получаем длительность видео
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

    # Detect if watermark is image or video
    watermark_ext = os.path.splitext(watermark_path)[1].lower()
    is_image = watermark_ext in ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')
    
    watermark_duration = 0.0
    if not is_image:
        # Получаем длительность водяного знака (video)
        watermark_duration_cmd = [
            ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', watermark_path
        ]
        watermark_duration_output = subprocess.run(watermark_duration_cmd, capture_output=True, text=True)
        if watermark_duration_output.returncode != 0:
            raise RuntimeError(f"Ошибка при получении длительности водяного знака '{watermark_path}': {watermark_duration_output.stderr}")
        watermark_duration = watermark_duration_output.stdout.strip()
        if not watermark_duration:
            raise RuntimeError(f"Не удалось получить длительность водяного знака '{watermark_path}'.")
        watermark_duration = float(watermark_duration)

    base_name = os.path.basename(video_path)
    output_path = os.path.join(output_dir, f'output_{base_name}')

    # Detect audio in base video
    audio_probe_cmd = [
        ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index',
        '-of', 'csv=p=0', video_path
    ]
    audio_probe = subprocess.run(audio_probe_cmd, capture_output=True, text=True)
    has_video_audio = bool(audio_probe.stdout.strip())
    
    # Detect audio in watermark (only if not image and not deleting)
    has_watermark_audio = False
    if not is_image and not delete_watermark_audio:
        wm_audio_probe_cmd = [
            ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index',
            '-of', 'csv=p=0', watermark_path
        ]
        wm_audio_probe = subprocess.run(wm_audio_probe_cmd, capture_output=True, text=True)
        has_watermark_audio = bool(wm_audio_probe.stdout.strip())

    # Calculate position overlay expression
    overlay_pos = _get_position_overlay(position)
    
    # Build size and opacity filters
    opacity_filter = f"format=yuva420p,colorchannelmixer=aa={opacity}" if opacity != 1.0 else "format=yuva420p"

    if is_image:
        # Image watermark - static overlay
        if size != 1.0:
            filter_chain = (
                f"[1:v][0:v]scale2ref[fg_raw][bg];"
                f"[fg_raw]scale=iw*{size}:ih*{size}[fg];"
                f"[fg]colorkey={delete_color}:0.3:0.1,{opacity_filter}[a];"
                f"[bg][a]overlay={overlay_pos}"
            )
        else:
            filter_chain = (
                f"[1:v][0:v]scale2ref[fg][bg];"
                f"[fg]colorkey={delete_color}:0.3:0.1,{opacity_filter}[a];"
                f"[bg][a]overlay={overlay_pos}"
            )
        
        command = [
            ffmpeg_path, '-i', video_path, '-i', watermark_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        # Handle audio for image watermark
        if has_video_audio and has_watermark_audio:
            command += ['-filter_complex:a', '[0:a][1:a]amix=inputs=2:duration=shortest[aout]', '-map', '[aout]', '-c:a', 'aac']
        elif has_video_audio:
            command += ['-c:a', 'copy']
        command += [output_path]
        loop_count = 0
    elif watermark_duration < video_duration:
        loop_count = int(video_duration // watermark_duration) + 1
        # Inputs: 0=watermark (looped), 1=video (base)
        if size != 1.0:
            filter_chain = (
                f"[0:v][1:v]scale2ref[fg_raw][bg];"
                f"[fg_raw]scale=iw*{size}:ih*{size}[fg];"
                f"[fg]colorkey={delete_color}:0.3:0.1,{opacity_filter}[a];"
                f"[a]trim=duration={video_duration}[a_trim];"
                f"[bg][a_trim]overlay={overlay_pos}"
            )
        else:
            filter_chain = (
                f"[0:v][1:v]scale2ref[fg][bg];"
                f"[fg]colorkey={delete_color}:0.3:0.1,{opacity_filter}[a];"
                f"[a]trim=duration={video_duration}[a_trim];"
                f"[bg][a_trim]overlay={overlay_pos}"
            )
        
        command = [
            ffmpeg_path, '-stream_loop', str(loop_count), '-i', watermark_path,
            '-i', video_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        # Handle audio for looped watermark video
        if has_video_audio and has_watermark_audio:
            command += ['-filter_complex:a', '[0:a][1:a]amix=inputs=2:duration=shortest[aout]', '-map', '[aout]', '-c:a', 'aac']
        elif has_video_audio:
            command += ['-map', '1:a', '-c:a', 'copy']
        command += [output_path]
    else:
        # Inputs: 0=video (base), 1=watermark
        if size != 1.0:
            filter_chain = (
                f"[1:v][0:v]scale2ref[fg_raw][bg];"
                f"[fg_raw]scale=iw*{size}:ih*{size}[fg];"
                f"[fg]colorkey={delete_color}:0.3:0.1,{opacity_filter}[a];"
                f"[a]trim=duration={video_duration}[a_trim];"
                f"[bg][a_trim]overlay={overlay_pos}"
            )
        else:
            filter_chain = (
                f"[1:v][0:v]scale2ref[fg][bg];"
                f"[fg]colorkey={delete_color}:0.3:0.1,{opacity_filter}[a];"
                f"[a]trim=duration={video_duration}[a_trim];"
                f"[bg][a_trim]overlay={overlay_pos}"
            )
        
        command = [
            ffmpeg_path, '-i', video_path, '-i', watermark_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        # Handle audio for non-looped watermark video
        if has_video_audio and has_watermark_audio:
            command += ['-filter_complex:a', '[0:a][1:a]amix=inputs=2:duration=shortest[aout]', '-map', '[aout]', '-c:a', 'aac']
        elif has_video_audio:
            command += ['-c:a', 'copy']
        command += [output_path]
        loop_count = 0

    report = {
        "video": video_path,
        "watermark": watermark_path,
        "watermark_type": "image" if is_image else "video",
        "output": output_path,
        "video_duration": video_duration,
        "watermark_duration": watermark_duration if not is_image else "N/A",
        "has_video_audio": has_video_audio,
        "has_watermark_audio": has_watermark_audio,
        "delete_watermark_audio": delete_watermark_audio,
        "loop_count": loop_count,
        "size": size,
        "position": position,
        "opacity": opacity,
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
    out = run_pair(args.video, args.watermark, output_folder, float(args.size), args.position, float(args.opacity), _to_bool(args.delete_watermark_audio))
    print(out)
    raise SystemExit(0)

# Batch mode
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]
watermark_files = [f for f in os.listdir(watermark_folder) if f.endswith(('.mp4', '.mov', '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'))]

if not video_files:
    print("В папке с видео нет файлов.")
    exit(1)

if not watermark_files:
    print("В папке с водяными знаками нет файлов.")
    exit(1)

# Обрабатываем каждое видео
for video in video_files:
    video_path = os.path.join(video_folder, video)

    video_duration_cmd = [
        ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', video_path
    ]

    video_duration_output = subprocess.run(video_duration_cmd, capture_output=True, text=True)

    if video_duration_output.returncode != 0:
        print(f"Ошибка при получении длительности видео '{video}': {video_duration_output.stderr}")
        continue

    video_duration = video_duration_output.stdout.strip()

    if not video_duration:
        print(f"Не удалось получить длительность видео '{video}'.")
        continue

    video_duration = float(video_duration)

    watermark = random.choice(watermark_files)
    watermark_path = os.path.join(watermark_folder, watermark)

    # Detect if watermark is image
    watermark_ext = os.path.splitext(watermark)[1].lower()
    is_image_batch = watermark_ext in ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')

    watermark_duration = 0.0
    if not is_image_batch:
        watermark_duration_cmd = [
            ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', watermark_path
        ]

        watermark_duration_output = subprocess.run(watermark_duration_cmd, capture_output=True, text=True)

        if watermark_duration_output.returncode != 0:
            print(f"Ошибка при получении длительности водяного знака '{watermark}': {watermark_duration_output.stderr}")
            continue

        watermark_duration = watermark_duration_output.stdout.strip()

        if not watermark_duration:
            print(f"Не удалось получить длительность водяного знака '{watermark}'.")
            continue

        watermark_duration = float(watermark_duration)

    # Detect audio
    audio_probe_cmd = [ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', video_path]
    audio_probe = subprocess.run(audio_probe_cmd, capture_output=True, text=True)
    has_audio = bool(audio_probe.stdout.strip())

    if is_image_batch:
        # Image watermark
        filter_chain = (
            f"[1:v][0:v]scale2ref[fg][bg];"
            f"[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];"
            f"[bg][a]overlay=W-w:0"
        )
        command = [
            ffmpeg_path, '-i', video_path, '-i', watermark_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        if has_audio:
            command += ['-c:a', 'copy']
        command += [os.path.join(output_folder, f'output_{video}')]
        loop_count = 0
    elif watermark_duration < video_duration:
        loop_count = int(video_duration // watermark_duration) + 1
        filter_chain = (
            f"[0:v][1:v]scale2ref[fg][bg];"
            f"[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];"
            f"[a]trim=duration={video_duration}[a_trim];"
            f"[bg][a_trim]overlay=W-w:0"
        )
        command = [
            ffmpeg_path, '-stream_loop', str(loop_count), '-i', watermark_path,
            '-i', video_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        if has_audio:
            command += ['-map', '1:a', '-c:a', 'copy']
        command += [os.path.join(output_folder, f'output_{video}')]
    else:
        filter_chain = (
            f"[1:v][0:v]scale2ref[fg][bg];"
            f"[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];"
            f"[a]trim=duration={video_duration}[a_trim];"
            f"[bg][a_trim]overlay=W-w:0"
        )
        command = [
            ffmpeg_path, '-i', video_path, '-i', watermark_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        if has_audio:
            command += ['-c:a', 'copy']
        command += [os.path.join(output_folder, f'output_{video}')]
        loop_count = 0

    try:
        logger.info(json.dumps({
            "video": video_path,
            "watermark": watermark_path,
            "watermark_type": "image" if is_image_batch else "video",
            "output": os.path.join(output_folder, f'output_{video}'),
            "video_duration": video_duration,
            "watermark_duration": watermark_duration if not is_image_batch else "N/A",
            "has_audio": has_audio,
            "loop_count": loop_count,
            "delete_color": delete_color,
            "command": ' '.join(command)
        }, ensure_ascii=False))
    except Exception:
        pass
    print(f"Запуск команды: {' '.join(command)}")

    try:
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Добавлен водяной знак '{watermark}' к видео '{video}'.")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при обработке '{video}': {e}")
        print(e.stdout.decode())
        print(e.stderr.decode())

print("Обработка завершена.")
