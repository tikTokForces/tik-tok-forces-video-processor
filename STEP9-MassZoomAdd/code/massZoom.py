import os
import subprocess
import configparser



# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')


# Создание файла конфигурации, если он не существует
config_file_path = os.path.join(script_dir, '../configs/configMassZoom.ini')
if not os.path.exists(config_file_path):
    raise FileNotFoundError(f"Файл конфигурации '{config_file_path}' не найден.")

# Чтение конфигурации из файла
config = configparser.ConfigParser()
config.read(config_file_path)

# Папки для входных и выходных видео
input_folder = os.path.join(script_dir,'../input_video')
output_folder = os.path.join(script_dir,'../output_video')

# Настройки зума
zoom_scale = float(config['VideoProcessing']['zoom_scale'])
zoom_duration = int(config['VideoProcessing']['zoom_duration'])
boxblur_strength = int(config['VideoProcessing']['boxblur_strength'])
scale_factor = float(config['VideoProcessing']['scale_factor'])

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

    # Команда для обработки видео без изменения звука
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
            f"[v2][v1]overlay=1:enable='gte(mod(t,{zoom_duration}),3)':x=0:y=0"
        ),
        '-vcodec', config['VideoProcessing']['video_codec'],
        '-pix_fmt', config['VideoProcessing']['pixel_format'],
        '-r', config['VideoProcessing']['frame_rate'],
        '-g', config['VideoProcessing']['gop_size'],
        '-b:v', config['VideoProcessing']['video_bitrate'],
        '-shortest',
        # Убираем все параметры, связанные со звуком
        '-threads', '0',
        '-preset', config['VideoProcessing']['preset'],
        '-crf', config['VideoProcessing']['crf'],
        output_path
    ]

    # Выполнение команды
    result = subprocess.run(command, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"Ошибка при обработке {video_file}: {result.stderr}")
    else:
        print(f"Обработка завершена для {video_file}")

print("Обработка всех видео завершена.")
