import subprocess
import os
import random
import shutil
import configparser


# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')



# Чтение конфигурационного файла
config = configparser.ConfigParser()
with open(os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Настройки путей
input_folder_1 = os.path.join(script_dir,'../inputMain')
input_folder_2 = os.path.join(script_dir,'../inputStare')
output_folder = os.path.join(script_dir,'../output')
temp_folder = os.path.join(script_dir,'temp')



# Настройки видео
orientation = config['video_settings']['orientation']
scale_width = int(config['video_settings']['scale_width'])
scale_height = int(config['video_settings']['scale_height'])

def get_video_duration(video_path):
    video_path = video_path.replace("\\", "/")
    command = [
        ffprobe_path,
        '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        video_path
    ]
    
    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        duration = float(result.stdout.decode('utf-8').strip())
        return duration
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при получении продолжительности видео: {e.stderr.decode('utf-8')}")
        return 0
    except ValueError as ve:
        print(f"Не удалось преобразовать продолжительность в число: {ve}")
        return 0

def create_temp_video(input_video, output_video, duration):
    if not os.path.exists(temp_folder):
        os.makedirs(temp_folder)

    temp_video = os.path.join(temp_folder, 'temp_video.mp4')
    command = [
        ffmpeg_path,
        '-stream_loop', '-1',
        '-i', input_video,
        '-t', str(duration),
        '-y',
        temp_video
    ]
    
    subprocess.run(command, check=True)
    shutil.move(temp_video, output_video)

def merge_videos(input_folder_1, input_folder_2, output_folder, orientation='vertical'):
    video_files_1 = [f for f in os.listdir(input_folder_1) if f.endswith(('.mp4', '.mkv', '.avi', '.mov'))]
    video_files_2 = [f for f in os.listdir(input_folder_2) if f.endswith(('.mp4', '.mkv', '.avi', '.mov'))]
    
    if not video_files_1 or not video_files_2:
        raise FileNotFoundError("Не удалось найти видео в одной или обеих папках.")

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    for video_1 in video_files_1:
        video_2 = random.choice(video_files_2)

        input_video_1 = os.path.join(input_folder_1, video_1)
        input_video_2 = os.path.join(input_folder_2, video_2)

        print(f"Используются следующие видео:\n- {input_video_1}\n- {input_video_2}")

        duration_1 = get_video_duration(input_video_1)
        duration_2 = get_video_duration(input_video_2)

        if duration_1 == 0 or duration_2 == 0:
            print(f"Не удалось получить продолжительность для одного из видео. Пропускаем.")
            continue

        output_video_name = f"{os.path.splitext(video_1)[0]}_{os.path.splitext(video_2)[0]}"
        output_video = os.path.join(output_folder, f"{output_video_name}_merged.mp4")

        if os.path.exists(output_video):
            print(f"Файл {output_video_name} уже существует, пропускаем.")
            continue

        if duration_2 < duration_1:
            temp_output = os.path.join(temp_folder, 'temp_video.mp4')
            create_temp_video(input_video_2, temp_output, duration_1)
            input_video_2 = temp_output

        resolution_1 = get_video_resolution(input_video_1)
        resolution_2 = get_video_resolution(input_video_2)

        if resolution_1 != resolution_2:
            input_video_2 = scale_video(input_video_2, resolution_1)

        if orientation == 'vertical':
            # Используем значения scale_width для вертикального объединения
            filter_complex = f"[0:v]scale={scale_width}:trunc(ih/2)*2[v0];[1:v]scale={scale_width}:trunc(ih/2)*2[v1];[v0][v1]vstack=inputs=2[v]"
            output_resolution = f"{scale_width}x{scale_height}"
        elif orientation == 'horizontal':
            # Для горизонтального объединения ширина итогового видео = ширина первого + ширина второго
            width_1, height_1 = resolution_1
            width_2, height_2 = resolution_2
            total_width = width_1 + width_2  # Сумма ширины обоих видео
            filter_complex = f"[0:v]scale={width_1}:trunc(ih/2)*2[v0];[1:v]scale={width_2}:trunc(ih/2)*2[v1];[v0][v1]hstack=inputs=2[v]"
            output_resolution = f"{total_width}x{max(height_1, height_2)}"  # Высота будет максимальной из двух видео
        else:
            raise ValueError("Ориентация должна быть 'vertical' или 'horizontal'")

        command = [
            ffmpeg_path, 
            '-i', input_video_1,
            '-i', input_video_2,
            '-t', str(duration_1),
            '-filter_complex', filter_complex,
            '-map', '[v]',
            '-map', '0:a',
            '-y',
            output_video
        ]
        
        subprocess.run(command, check=True)

    if os.path.exists(temp_folder):
        shutil.rmtree(temp_folder)

def get_video_resolution(video_path):
    video_path = video_path.replace("\\", "/")
    command = [
        ffprobe_path,
        '-v', 'error',
        '-select_streams', 'v:0',
        '-show_entries', 'stream=width,height',
        '-of', 'default=noprint_wrappers=1:nokey=1',
        video_path
    ]

    try:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        width, height = map(int, result.stdout.decode('utf-8').strip().split('\n'))
        return width, height
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при получении разрешения видео: {e.stderr.decode('utf-8')}")
        return 0, 0

def scale_video(input_video, target_resolution):
    temp_video = os.path.join(temp_folder, 'scaled_video.mp4')
    if not os.path.exists(os.path.dirname(temp_video)):
        os.makedirs(os.path.dirname(temp_video))

    width, height = target_resolution
    command = [
        ffmpeg_path, 
        '-i', input_video, 
        '-vf', f'scale={width}:{height}', 
        '-y', 
        temp_video
    ]
    
    subprocess.run(command, check=True)
    
    return temp_video

# Пример использования
merge_videos(input_folder_1, input_folder_2, output_folder, orientation=orientation)
