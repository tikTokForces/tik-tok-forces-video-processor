import os
import subprocess
import configparser



# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')



# Создание файла конфигурации, если он не существует
config_file_path = os.path.join(script_dir, '../configs/configMassZoomAudio.ini')
if not os.path.exists(config_file_path):
    raise FileNotFoundError(f"Файл конфигурации '{config_file_path}' не найден.")

# Чтение конфигурации из файла
config = configparser.ConfigParser()
try:
    config.read(config_file_path, encoding='utf-8')
except Exception as e:
    print(f"Ошибка при чтении конфигурации: {e}")

# Папки для входных и выходных видео
input_folder = os.path.join(script_dir, '../input_video')
output_folder = os.path.join(script_dir, '../output_video')


# Настройки зума
zoom_scale = float(config['VideoProcessing']['zoom_scale'])
zoom_duration = int(config['VideoProcessing']['zoom_duration'])
boxblur_strength = int(config['VideoProcessing']['boxblur_strength'])
scale_factor = float(config['VideoProcessing']['scale_factor'])

# Настройки для аудиофильтров
audio_settings = {
    'gain1': config.getint('AudioFilters', 'gain1'),
    'frequency1': config.getint('AudioFilters', 'frequency1'),
    'gain2': config.getint('AudioFilters', 'gain2'),
    'echo_delay': config.getfloat('AudioFilters', 'echo_delay'),
    'echo_decay': config.getfloat('AudioFilters', 'echo_decay'),
    'bass_gain1': config.getint('AudioFilters', 'bass_gain1'),
    'bass_freq1': config.getint('AudioFilters', 'bass_freq1'),
    'bass_width1': config.getint('AudioFilters', 'bass_width1'),
    'bass_gain2': config.getint('AudioFilters', 'bass_gain2'),
    'bass_freq2': config.getint('AudioFilters', 'bass_freq2'),
    'bass_width2': config.getint('AudioFilters', 'bass_width2'),
    'highpass_freq': config.getint('AudioFilters', 'highpass_freq'),
    'lowpass_freq': config.getint('AudioFilters', 'lowpass_freq'),
    'final_volume': config.getint('AudioFilters', 'final_volume'),
}

# Создайте выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Получите список всех видеофайлов в папке input
video_extensions = tuple(config['VideoProcessing']['video_extensions'].split(', '))
video_files = [f for f in os.listdir(input_folder) if f.lower().endswith(video_extensions)]

for video_file in video_files:
    input_path = os.path.join(input_folder, video_file)
    output_path = os.path.join(output_folder, f"{os.path.splitext(video_file)[0]}.mp4")

    # Получите информацию о видео
    probe_command = [ffprobe_path, '-v', 'error', '-show_entries', 'stream=width,height,duration', '-of', 'default=noprint_wrappers=1', input_path]
    video_info = subprocess.run(probe_command, capture_output=True, text=True)

    # Извлечение размеров и продолжительности
    video_properties = {}
    for line in video_info.stdout.strip().splitlines():
        key, value = line.split('=')
        video_properties[key] = value

    width = int(video_properties.get('width', 0))
    height = int(video_properties.get('height', 0))
    duration = float(video_properties.get('duration', 0))

    # Проверьте наличие аудиодорожки
    probe_audio_command = [ffprobe_path, '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=codec_type', '-of', 'default=noprint_wrappers=1:nokey=1', input_path]
    audio_stream = subprocess.run(probe_audio_command, capture_output=True, text=True)

    # Определите, нужно ли использовать аудиофильтры
    use_audio_filters = config.getboolean('VideoProcessing', 'use_audio_filters')
    
    if use_audio_filters and audio_stream.stdout.strip() == 'audio':
        audio_filters = (
            f"[0:a]atempo=1[a1];"
            f"[a1]bass=frequency={audio_settings['frequency1']}:gain={audio_settings['gain1']}[a2];"
            f"[a2]volume={audio_settings['gain2']}dB[a3];"
            f"[a3]aecho=1:{audio_settings['echo_delay']}:{audio_settings['echo_decay']}:0.4[a4];"
            f"[a4]bass=g={audio_settings['bass_gain1']}:f={audio_settings['bass_freq1']}:w={audio_settings['bass_width1']}[a5];"
            f"[a5]bass=g={audio_settings['bass_gain2']}:f={audio_settings['bass_freq2']}:w={audio_settings['bass_width2']}[a6];"
            f"[a6]highpass=f={audio_settings['highpass_freq']}[a7];"
            f"[a7]lowpass=f={audio_settings['lowpass_freq']}[a8];"
            f"[a8]volume={audio_settings['final_volume']}[a9];"
            "amovie=../aud/bg1.mp4:loop=9999,volume=1[a10];"
            "[a9][a10]amix=duration=shortest"
        )
    else:
        audio_filters = "[0:a]anull[a1];"

    # Команда для обработки видео
    command = [
        ffmpeg_path,
        '-y',
        '-ss', '4',
        '-i', input_path,
        '-filter_complex', (
            "[0:v]scale=iw:ih[v2];"
            f"[0:v]crop=in_w/{zoom_scale}:in_h/{zoom_scale}:"
            f"(in_w-out_w)/{zoom_scale}+((in_w-out_w)/{zoom_scale})*sin(t*0.5):"
            f"(in_h-out_h)/{zoom_scale}+((in_h-out_h)/{zoom_scale})*sin(t*0.2),"
            f"boxblur={boxblur_strength}:{boxblur_strength},scale=iw*{scale_factor}:ih*{scale_factor}[v1];"
            f"[v2][v1]overlay=1:enable='gte(mod(t,{zoom_duration}),3)':x=0:y=0;"
            f"{audio_filters}"
        ),
        '-vcodec', config['VideoProcessing']['video_codec'],
        '-pix_fmt', config['VideoProcessing']['pixel_format'],
        '-r', config['VideoProcessing']['frame_rate'],
        '-g', config['VideoProcessing']['gop_size'],
        '-b:v', config['VideoProcessing']['video_bitrate'],
        '-shortest',
        '-acodec', config['VideoProcessing']['audio_codec'],
        '-b:a', config['VideoProcessing']['audio_bitrate'],
        '-ar', config['VideoProcessing']['sample_rate'],
        '-metadata', 'title=',
        '-metadata', 'artist=',
        '-metadata', 'album_artist=',
        '-metadata', 'album=',
        '-metadata', 'date=',
        '-metadata', 'track=',
        '-metadata', 'genre=',
        '-metadata', 'publisher=',
        '-metadata', 'encoded_by=',
        '-metadata', 'copyright=',
        '-metadata', 'composer=',
        '-metadata', 'performer=',
        '-metadata', 'TIT1=',
        '-metadata', 'TIT3=',
        '-metadata', 'disc=',
        '-metadata', 'TKEY=',
        '-metadata', 'TBPM=',
        '-metadata', 'language=eng',
        '-metadata', 'encoder=',
        '-threads', '0',
        '-preset', config['VideoProcessing']['preset'],
        '-crf', config['VideoProcessing']['crf'],
        output_path
    ]

    # Вывод отладочной информации
    print(f"Команда для обработки: {' '.join(command)}")
    print(f"Audio Filters: {audio_filters}")

    # Выполнение команды
    result = subprocess.run(command, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"Ошибка при обработке {video_file}: {result.stderr}")
    else:
        print(f"Обработка завершена для {video_file}")

print("Обработка всех видео завершена.")
