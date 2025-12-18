import os
import subprocess
import random
import configparser
import shutil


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
video_backgrounds_dir =  os.path.join(script_dir, '../video_backgrounds/')  # Используем видеофоны  
output_dir =os.path.join(script_dir, '../output_video/')

background_width = int(config['video_settings']['background_width'])
background_height = int(config['video_settings']['background_height'])
crop_factor = float(config['video_settings']['crop_factor'])

# Создаем выходную папку, если она не существует
os.makedirs(output_dir, exist_ok=True)

# Папка для временных файлов
temp_dir = os.path.join(os.getcwd(), os.path.join(script_dir, './temp'))

# Проверка на пустоту папки temp перед началом работы
if os.path.exists(temp_dir):
    # Если папка не пустая, удаляем её содержимое
    for root, dirs, files in os.walk(temp_dir, topdown=False):
        for name in files:
            os.remove(os.path.join(root, name))  # Удаляем файл
        for name in dirs:
            os.rmdir(os.path.join(root, name))  # Удаляем пустую папку
else:
    os.makedirs(temp_dir)  # Если папка не существует, создаем её

print("Папка temp подготовлена и пуста.")

# Функция для получения длительности видео в секундах
def get_video_duration(video_path):
    result = subprocess.run(
        [ffprobe_path, '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', video_path],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    return float(result.stdout.decode().strip())

# Функция для получения случайного фонового видео
def get_random_background():
    # Получаем список всех видеофайлов из папки с фонами
    backgrounds = [f for f in os.listdir(video_backgrounds_dir) if f.endswith(('.mp4', '.mov', '.avi'))]  # Поддерживаемые видеоформаты
    return os.path.join(video_backgrounds_dir, random.choice(backgrounds))  # Возвращаем путь к случайному видеофону

# Функция для зацикливания фонового видео по длине основного видео
def loop_background_video(background_file, input_duration):
    # Получаем длительность фонового видео
    background_duration = get_video_duration(background_file)
    
    # Считаем, сколько раз нужно зациклить фоновое видео
    loop_count = int(input_duration // background_duration) + 1  # Количество циклов для фона

    # Временный файл для зацикленного фона
    background_file_temp = os.path.join(temp_dir, 'background_looped.mp4')
    
    # Запускаем зацикливание
    loop_command = [
        ffmpeg_path, '-stream_loop', str(loop_count), '-i', background_file,
        '-c', 'copy', background_file_temp
    ]
    
    result = subprocess.run(loop_command, stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    if result.returncode != 0:
        print("Ошибка при зацикливании фонового видео:", result.stderr.decode())
        return None

    # Обрезаем зацикленное видео, чтобы оно не было длиннее основного видео
    trimmed_background_file = os.path.join(temp_dir, 'background_trimmed.mp4')
    trim_command = [
        ffmpeg_path, '-i', background_file_temp, '-t', str(input_duration),
        '-c', 'copy', trimmed_background_file
    ]
    subprocess.run(trim_command)
    
    # Удаляем временное зацикленное видео
    os.remove(background_file_temp)

    print(f"Фоновое видео зациклено и обрезано до {input_duration} секунд.")
    
    return trimmed_background_file  # Возвращаем путь к обрезанному видео

# Функция для обработки видео
def process_video(input_file, output_file, background_file):
    input_duration = get_video_duration(input_file)  # Длительность основного видео

    # Получаем длительность фонового видео
    background_duration = get_video_duration(background_file)
    
    # Инициализация переменной background_file_temp
    background_file_temp = None
    
    # Если фоновое видео короче, зацикливаем его
    if background_duration < input_duration:
        background_file = loop_background_video(background_file, input_duration)
        if not background_file:
            return  # Прерываем выполнение, если ошибка зацикливания
        
    # Если фоновое видео длиннее, обрезаем его по длине основного видео
    elif background_duration > input_duration:
        background_file_temp = os.path.join(temp_dir, 'background_trimmed.mp4')
        trim_command = [
            ffmpeg_path, '-i', background_file, '-t', str(input_duration), '-c', 'copy', background_file_temp
        ]
        subprocess.run(trim_command)  # Обрезаем фоновое видео по длине основного
        background_file = background_file_temp  # Используем обрезанное фоновое видео
        print(f"Фоновое видео обрезано до {input_duration} секунд.")
    
    # Формируем команду для обработки видео с фоновым видео
    command = [
        ffmpeg_path,
        '-i', input_file,
        '-i', background_file,
        '-filter_complex', (
            f"[1:v]scale={background_width}:{background_height},setsar=1[bg];"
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
    
    # Удаляем временные файлы, если они использовались
    if background_file_temp and os.path.exists(background_file_temp):
        os.remove(background_file_temp)
        print(f"Временный файл {background_file_temp} удален.")
    
    # Удаляем все временные файлы, связанные с обработкой этого видео
    for temp_file in os.listdir(temp_dir):
        temp_file_path = os.path.join(temp_dir, temp_file)
        if os.path.isfile(temp_file_path):
            os.remove(temp_file_path)
            print(f"Временный файл {temp_file} удален из {temp_dir}.")

# Цикл по всем видеофайлам в директории
for filename in os.listdir(input_dir):
    if filename.endswith(('.mp4', '.mov', '.avi')):  # Поддерживаемые форматы
        input_file = os.path.join(input_dir, filename)
        output_file = os.path.join(output_dir, f'{filename}')
        background_file = get_random_background()  # Получаем случайный фон (видео)

        # Обработка видео
        process_video(input_file, output_file, background_file)
        print(f'Обработано: {filename} с фоном {background_file}')

# Очищаем и удаляем папку temp и её содержимое
try:
    shutil.rmtree(temp_dir)
    print(f'Папка {temp_dir} удалена.')
except Exception as e:
    print(f"Ошибка при удалении папки {temp_dir}: {e}")

print('Все файлы обработаны и сохранены в', output_dir)

