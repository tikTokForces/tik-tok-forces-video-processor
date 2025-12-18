import os
import subprocess
import configparser


# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))


# Загружаем конфигурации
config = configparser.ConfigParser()
with open(os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)




# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')



# Папка с видеофайлами
input_dir = os.path.join(script_dir, '../input_video/')
# Папка для сохранения обработанных видео
output_dir = os.path.join(script_dir, '../output_video/')

# Создаем выходную папку, если она не существует
os.makedirs(output_dir, exist_ok=True)

# Получаем настройки из конфигурации
font_path = config['video_settings']['font_path']
brightness = config['video_settings']['brightness']
contrast = config['video_settings']['contrast']
blur = config['video_settings']['blur']
watermark_type = config['video_settings']['watermark_type']
watermark_text = config['video_settings']['watermark_text']
watermark_size = config['video_settings']['watermark_size']
vignette = config['video_settings']['vignette']
watermark_image = config['video_settings']['watermark_image']

# Функция для обработки видео
def process_video(input_file, output_file):
    filters = [
        f"eq=brightness={brightness}:contrast={contrast}",
        f"boxblur={blur}",
        f"vignette={vignette}"
    ]

    if watermark_type == 'text':
        filters.append(f"drawtext=fontfile='{font_path}':text='{watermark_text}':x=10:y=10:fontsize={watermark_size}:fontcolor=white")
    elif watermark_type == 'image':
        filters.append(f"movie='{watermark_image}' [watermark]; [0:v][watermark] overlay=W-w-10:H-h-10")

    # Соединяем фильтры
    filter_string = ', '.join(filters)

    command = [
        ffmpeg_path,
        '-i', input_file,
        '-filter_complex', filter_string,
        '-c:v', 'libx264',
        '-preset', 'fast',
        '-crf', '23',
        output_file
    ]

    # Выполнение команды и получение логов
    result = subprocess.run(command, stderr=subprocess.PIPE, stdout=subprocess.PIPE)

    # Проверка на ошибки
    if result.returncode != 0:
        print("Ошибка при обработке файла:", input_file)
        print(result.stderr.decode())

# Цикл по всем видеофайлам в директории
for filename in os.listdir(input_dir):
    if filename.endswith(('.mp4', '.mov', '.avi')):  # Поддерживаемые форматы
        input_file = os.path.join(input_dir, filename)
        output_file = os.path.join(output_dir, f'processed_{filename}')

        # Обработка видео
        process_video(input_file, output_file)
        print(f'Обработано: {filename}')

print('Все файлы обработаны и сохранены в', output_dir)
