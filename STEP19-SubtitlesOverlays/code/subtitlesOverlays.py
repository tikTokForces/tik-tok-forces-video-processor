import os
import random
import subprocess
import configparser
import argparse
import shutil
import logging
import json
import tempfile
import sys
from pathlib import Path

# Add project root to path for database imports
PROJECT_ROOT = Path(__file__).parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Try to import database helper (graceful fallback if not available)
try:
    from database.step_helper import log_video_processing, StepDatabaseLogger
    DATABASE_ENABLED = True
    print("✅ Database logging enabled for subtitles processing")
except ImportError as e:
    DATABASE_ENABLED = False
    print(f"⚠️  Database logging disabled: {e}")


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
parser.add_argument('--subtitle', help='Path to subtitle overlay video OR text string to overlay')
parser.add_argument('--subtitle_text', help='Text to overlay as subtitle (alternative to video file)')
parser.add_argument('--output_dir', help='Directory to write output video')
parser.add_argument('--size', help='Subtitle size as fraction of video (0.0-1.0, default 1.0) or font size for text', default='1.0')
parser.add_argument('--position', help='Position: top-left, top-right, bottom-left, bottom-right, center (default: bottom-center)', default='bottom-center')
parser.add_argument('--opacity', help='Subtitle opacity (0.0-1.0, default 1.0)', default='1.0')
parser.add_argument('--delete_subtitle_audio', help='If true, only keep base video audio (default: true)', default='true')
parser.add_argument('--font_size', help='Font size for text subtitles (default: 48)', default='48')
parser.add_argument('--font_color', help='Font color for text subtitles (default: white)', default='white')
parser.add_argument('--auto_transcribe', help='Auto-transcribe video audio to text subtitle (requires openai-whisper)', default='false')
parser.add_argument('--whisper_model', help='Whisper model: tiny, base, small, medium, large (default: base)', default='base')
parser.add_argument('--use_srt', help='Generate SRT subtitle file with timestamps (default: false)', default='false')
args, _ = parser.parse_known_args()

# Папки с видео и футажами (defaults)
video_folder = os.path.join(script_dir, '../input_video/')
subtitle_folder = os.path.join(script_dir, '../footages/')
output_folder = os.path.join(script_dir, '../output_video/')
if args.output_dir:
    output_folder = args.output_dir

os.makedirs(output_folder, exist_ok=True)

# Logging setup
logger = logging.getLogger("subtitles")
logger.setLevel(logging.INFO)
log_file = os.path.join(output_folder, "subtitles_process_log.jsonl")
_fh = logging.FileHandler(log_file, encoding="utf-8")
_fh.setLevel(logging.INFO)
_fh.setFormatter(logging.Formatter('%(message)s'))
if not any(isinstance(h, logging.FileHandler) and getattr(h, 'baseFilename', None) == _fh.baseFilename for h in logger.handlers):
    logger.addHandler(_fh)

def _to_bool(val: str) -> bool:
    return str(val).strip().lower() in ("1", "true", "yes", "y")

single_mode = bool(args.video and (args.subtitle or args.subtitle_text or _to_bool(args.auto_transcribe)))

def _get_position_text(position: str) -> tuple:
    """Return ffmpeg drawtext x,y position based on position name."""
    positions = {
        'top-left': ('10', '10'),
        'top-right': ('w-tw-10', '10'),
        'top-center': ('(w-tw)/2', '10'),
        'bottom-left': ('10', 'h-th-10'),
        'bottom-right': ('w-tw-10', 'h-th-10'),
        'bottom-center': ('(w-tw)/2', 'h-th-10'),
        'center': ('(w-tw)/2', '(h-th)/2')
    }
    return positions.get(position.lower(), ('(w-tw)/2', 'h-th-10'))

def _get_position_overlay(position: str) -> str:
    """Return ffmpeg overlay position expression based on position name."""
    positions = {
        'top-left': '0:0',
        'top-right': 'W-w:0',
        'top-center': '(W-w)/2:0',
        'bottom-left': '0:H-h',
        'bottom-right': 'W-w:H-h',
        'bottom-center': '(W-w)/2:H-h',
        'center': '(W-w)/2:(H-h)/2'
    }
    return positions.get(position.lower(), '(W-w)/2:H-h')

def transcribe_audio(video_path: str, whisper_model: str = 'base', word_timestamps: bool = False):
    """Extract audio from video and transcribe using Whisper."""
    try:
        import whisper
    except ImportError:
        raise RuntimeError("openai-whisper not installed. Run: pip install openai-whisper")
    
    # Extract audio to temporary file
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp_audio:
        audio_path = tmp_audio.name
    
    try:
        print(f"[Transcribe] Extracting audio from {video_path}...")
        extract_cmd = [
            ffmpeg_path, '-i', video_path,
            '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
            '-y',  # Overwrite without asking
            audio_path
        ]
        extract_result = subprocess.run(extract_cmd, check=True, capture_output=True, text=True)
        print(f"[Transcribe] Audio extracted to {audio_path}")
        
        # Load Whisper model and transcribe
        print(f"[Transcribe] Loading Whisper model '{whisper_model}'...")
        model = whisper.load_model(whisper_model)
        print(f"[Transcribe] Model loaded, starting transcription...")
        result = model.transcribe(audio_path, fp16=False, word_timestamps=word_timestamps)
        transcribed_text = result['text'].strip()
        print(f"[Transcribe] Transcription complete: {transcribed_text[:100]}...")
        
        return result  # Return full result with segments
    except subprocess.CalledProcessError as e:
        print(f"[Transcribe] FFmpeg error: {e.stderr}")
        raise RuntimeError(f"Failed to extract audio: {e.stderr}")
    except Exception as e:
        print(f"[Transcribe] Error: {e}")
        raise
    finally:
        # Clean up temp audio file
        if os.path.exists(audio_path):
            os.unlink(audio_path)
            print(f"[Transcribe] Cleaned up temp file {audio_path}")

def generate_srt(segments: list, output_path: str):
    """Generate SRT subtitle file from Whisper segments."""
    with open(output_path, 'w', encoding='utf-8') as f:
        for i, segment in enumerate(segments, start=1):
            start = segment['start']
            end = segment['end']
            text = segment['text'].strip()
            
            # Convert to SRT time format: HH:MM:SS,mmm
            start_time = f"{int(start//3600):02d}:{int((start%3600)//60):02d}:{int(start%60):02d},{int((start%1)*1000):03d}"
            end_time = f"{int(end//3600):02d}:{int((end%3600)//60):02d}:{int(end%60):02d},{int((end%1)*1000):03d}"
            
            f.write(f"{i}\n")
            f.write(f"{start_time} --> {end_time}\n")
            f.write(f"{text}\n")
            f.write("\n")

def run_pair(video_path: str, subtitle_path: str, output_dir: str, size: float = 1.0, position: str = 'bottom-center', opacity: float = 1.0, delete_subtitle_audio: bool = True, subtitle_text: str = None, font_size: int = 48, font_color: str = 'white', auto_transcribe: bool = False, whisper_model: str = 'base', use_srt: bool = False):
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

    # Auto-transcribe if requested
    transcribe_result = None
    if auto_transcribe and not subtitle_text:
        print(f"Transcribing audio from {video_path} using Whisper model {whisper_model}...")
        transcribe_result = transcribe_audio(video_path, whisper_model, word_timestamps=use_srt)
        subtitle_text = transcribe_result['text'].strip()
        print(f"Transcription: {subtitle_text}")
        
        # Generate SRT file if requested
        if use_srt and 'segments' in transcribe_result:
            srt_path = os.path.join(output_dir, f"{os.path.splitext(os.path.basename(video_path))[0]}.srt")
            generate_srt(transcribe_result['segments'], srt_path)
            print(f"[Transcribe] SRT file generated: {srt_path}")
    
    # Check if using text subtitle or video subtitle
    is_text_subtitle = bool(subtitle_text)
    subtitle_duration = 0.0
    
    if not is_text_subtitle:
        # Получаем длительность субтитров (video file)
        subtitle_duration_cmd = [
            ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', subtitle_path
        ]
        subtitle_duration_output = subprocess.run(subtitle_duration_cmd, capture_output=True, text=True)
        if subtitle_duration_output.returncode != 0:
            raise RuntimeError(f"Ошибка при получении длительности субтитров '{subtitle_path}': {subtitle_duration_output.stderr}")
        subtitle_duration = subtitle_duration_output.stdout.strip()
        if not subtitle_duration:
            raise RuntimeError(f"Не удалось получить длительность субтитров '{subtitle_path}'.")
        subtitle_duration = float(subtitle_duration)

    base_name = os.path.basename(video_path)
    output_path = os.path.join(output_dir, f'output_{base_name}')

    # Detect audio in base video
    audio_probe_cmd = [
        ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index',
        '-of', 'csv=p=0', video_path
    ]
    audio_probe = subprocess.run(audio_probe_cmd, capture_output=True, text=True)
    has_video_audio = bool(audio_probe.stdout.strip())
    
    # Detect audio in subtitles (only if not text and not deleting)
    has_subtitle_audio = False
    if not is_text_subtitle and not delete_subtitle_audio:
        sub_audio_probe_cmd = [
            ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index',
            '-of', 'csv=p=0', subtitle_path
        ]
        sub_audio_probe = subprocess.run(sub_audio_probe_cmd, capture_output=True, text=True)
        has_subtitle_audio = bool(sub_audio_probe.stdout.strip())

    # Handle text subtitle mode
    if is_text_subtitle:
        # Check if we have SRT file with timestamps
        srt_path = None
        if use_srt and transcribe_result and 'segments' in transcribe_result:
            srt_path = os.path.join(output_dir, f"{os.path.splitext(os.path.basename(video_path))[0]}.srt")
        
        if srt_path and os.path.exists(srt_path):
            # Use SRT file for timed subtitles
            # Escape path for ffmpeg
            escaped_srt = srt_path.replace('\\', '/').replace(':', '\\\\:')
            filter_chain = f"subtitles={escaped_srt}:force_style='FontSize={font_size},PrimaryColour=&H{font_color}&,Alignment=2'"
            
            command = [
                ffmpeg_path, '-i', video_path,
                '-vf', filter_chain,
                '-t', str(video_duration)
            ]
            if has_video_audio:
                command += ['-c:a', 'copy']
            command += [output_path]
            loop_count = 0
            
            report = {
                "video": video_path,
                "subtitle_type": "srt",
                "srt_file": srt_path,
                "auto_transcribed": auto_transcribe,
                "whisper_model": whisper_model if auto_transcribe else None,
                "output": output_path,
                "video_duration": video_duration,
                "has_video_audio": has_video_audio,
                "font_size": font_size,
                "font_color": font_color,
                "command": ' '.join(command)
            }
            try:
                logger.info(json.dumps(report, ensure_ascii=False))
            except Exception:
                pass
            print(f"Запуск команды: {' '.join(command)}")
            subprocess.run(command, check=True)
            return output_path
        else:
            # Use drawtext filter for static text overlay
            x_pos, y_pos = _get_position_text(position)
            # Write text to temp file to avoid escaping issues
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as tmp_text:
                tmp_text.write(subtitle_text)
                text_file_path = tmp_text.name
            
            try:
                alpha_val = opacity
                
                filter_chain = f"drawtext=textfile={text_file_path}:fontsize={font_size}:fontcolor={font_color}@{alpha_val}:x={x_pos}:y={y_pos}"
                
                command = [
                    ffmpeg_path, '-i', video_path,
                    '-vf', filter_chain,
                    '-t', str(video_duration)
                ]
                if has_video_audio:
                    command += ['-c:a', 'copy']
                command += [output_path]
                loop_count = 0
                
                report = {
                    "video": video_path,
                    "subtitle_text": subtitle_text,
                    "subtitle_type": "text",
                    "auto_transcribed": auto_transcribe,
                    "whisper_model": whisper_model if auto_transcribe else None,
                    "output": output_path,
                    "video_duration": video_duration,
                    "has_video_audio": has_video_audio,
                    "font_size": font_size,
                    "font_color": font_color,
                    "position": position,
                    "opacity": opacity,
                    "command": ' '.join(command)
                }
                try:
                    logger.info(json.dumps(report, ensure_ascii=False))
                except Exception:
                    pass
                print(f"Запуск команды: {' '.join(command)}")
                subprocess.run(command, check=True)
                return output_path
            finally:
                # Clean up temp text file
                if os.path.exists(text_file_path):
                    os.unlink(text_file_path)

    # Calculate position overlay expression for video overlay
    overlay_pos = _get_position_overlay(position)
    
    # Build opacity filter
    opacity_filter = f"format=yuva420p,colorchannelmixer=aa={opacity}" if opacity != 1.0 else "format=yuva420p"

    if subtitle_duration < video_duration:
        loop_count = int(video_duration // subtitle_duration) + 1
        # Inputs: 0=subtitle (looped), 1=video (base)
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
            ffmpeg_path, '-stream_loop', str(loop_count), '-i', subtitle_path,
            '-i', video_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        # Handle audio for looped subtitle video
        if has_video_audio and has_subtitle_audio:
            command += ['-filter_complex:a', '[0:a][1:a]amix=inputs=2:duration=shortest[aout]', '-map', '[aout]', '-c:a', 'aac']
        elif has_video_audio:
            command += ['-map', '1:a', '-c:a', 'copy']
        command += [output_path]
    else:
        # Inputs: 0=video (base), 1=subtitle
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
            ffmpeg_path, '-i', video_path, '-i', subtitle_path,
            '-filter_complex', filter_chain,
            '-t', str(video_duration)
        ]
        # Handle audio for non-looped subtitle video
        if has_video_audio and has_subtitle_audio:
            command += ['-filter_complex:a', '[0:a][1:a]amix=inputs=2:duration=shortest[aout]', '-map', '[aout]', '-c:a', 'aac']
        elif has_video_audio:
            command += ['-c:a', 'copy']
        command += [output_path]
        loop_count = 0

    report = {
        "video": video_path,
        "subtitle": subtitle_path,
        "output": output_path,
        "video_duration": video_duration,
        "subtitle_duration": subtitle_duration,
        "has_video_audio": has_video_audio,
        "has_subtitle_audio": has_subtitle_audio,
        "delete_subtitle_audio": delete_subtitle_audio,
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
    
    # Log to database if enabled
    if DATABASE_ENABLED:
        try:
            log_video_processing(
                input_path=video_path,
                output_path=output_path,
                processing_type="subtitles_add",
                parameters={
                    "subtitle": subtitle_path if subtitle_path else None,
                    "subtitle_text": subtitle_text if subtitle_text else None,
                    "position": position,
                    "size": size,
                    "opacity": opacity,
                    "font_size": font_size if subtitle_text else None,
                    "font_color": font_color if subtitle_text else None,
                    "delete_subtitle_audio": delete_subtitle_audio,
                    "video_duration": video_duration,
                    "subtitle_duration": subtitle_duration,
                    "loop_count": loop_count
                }
            )
        except Exception as e:
            print(f"⚠️  Database logging failed: {e}")
    
    return output_path

if single_mode:
    out = run_pair(
        args.video, 
        args.subtitle, 
        output_folder, 
        float(args.size), 
        args.position, 
        float(args.opacity), 
        _to_bool(args.delete_subtitle_audio),
        args.subtitle_text,
        int(args.font_size),
        args.font_color,
        _to_bool(args.auto_transcribe),
        args.whisper_model,
        _to_bool(args.use_srt)
    )
    print(out)
    raise SystemExit(0)

# Batch mode
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]
subtitle_files = [f for f in os.listdir(subtitle_folder) if f.endswith(('.mp4', '.mov'))]

if not video_files:
    print("В папке с видео нет файлов.")
    exit(1)

if not subtitle_files:
    print("В папке с субтитрами нет файлов.")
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

    subtitle = random.choice(subtitle_files)
    subtitle_path = os.path.join(subtitle_folder, subtitle)

    subtitle_duration_cmd = [
        ffprobe_path, '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', subtitle_path
    ]

    subtitle_duration_output = subprocess.run(subtitle_duration_cmd, capture_output=True, text=True)

    if subtitle_duration_output.returncode != 0:
        print(f"Ошибка при получении длительности субтитров '{subtitle}': {subtitle_duration_output.stderr}")
        continue

    subtitle_duration = subtitle_duration_output.stdout.strip()

    if not subtitle_duration:
        print(f"Не удалось получить длительность субтитров '{subtitle}'.")
        continue

    subtitle_duration = float(subtitle_duration)

    # Detect audio
    audio_probe_cmd = [ffprobe_path, '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', video_path]
    audio_probe = subprocess.run(audio_probe_cmd, capture_output=True, text=True)
    has_audio = bool(audio_probe.stdout.strip())

    if subtitle_duration < video_duration:
        loop_count = int(video_duration // subtitle_duration) + 1
        filter_chain = (
            f"[0:v][1:v]scale2ref[fg][bg];"
            f"[fg]colorkey={delete_color}:0.3:0.1,format=yuva420p[a];"
            f"[a]trim=duration={video_duration}[a_trim];"
            f"[bg][a_trim]overlay=(W-w)/2:H-h"
        )
        command = [
            ffmpeg_path, '-stream_loop', str(loop_count), '-i', subtitle_path,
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
            f"[bg][a_trim]overlay=(W-w)/2:H-h"
        )
        command = [
            ffmpeg_path, '-i', video_path, '-i', subtitle_path,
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
            "subtitle": subtitle_path,
            "output": os.path.join(output_folder, f'output_{video}'),
            "video_duration": video_duration,
            "subtitle_duration": subtitle_duration,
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
        print(f"Добавлены субтитры '{subtitle}' к видео '{video}'.")
        
        # Log to database if enabled (batch mode)
        if DATABASE_ENABLED:
            try:
                output_path = os.path.join(output_folder, f'output_{video}')
                log_video_processing(
                    input_path=video_path,
                    output_path=output_path,
                    processing_type="subtitles_add_batch",
                    parameters={
                        "subtitle": subtitle_path,
                        "video_duration": video_duration,
                        "subtitle_duration": subtitle_duration,
                        "loop_count": loop_count,
                        "has_audio": has_audio
                    }
                )
            except Exception as e:
                print(f"⚠️  Database logging failed: {e}")
                
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при обработке '{video}': {e}")
        print(e.stdout.decode())
        print(e.stderr.decode())

print("Обработка завершена.")
