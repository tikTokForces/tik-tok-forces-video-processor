import os
import subprocess
import re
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


# Получаем значение из конфигурации
try:
    cut_seconds = int(config['settings']['trim_end_time'])
except KeyError:
    print("Ошибка: Параметр 'trim_end_time' не найден в конфигурации.")
    exit(1)
except ValueError:
    print("Ошибка: Значение 'trim_end_time' должно быть целым числом.")
    exit(1)

# Папки для входных и выходных файлов
input_folder = os.path.join(script_dir, '../input')
output_folder = os.path.join(script_dir, '../output')

# Убедитесь, что папка output существует
if not os.path.exists(output_folder):
    os.makedirs(output_folder)

# Функция для получения продолжительности видео
def get_video_duration(file_path):
    command = [
        ffmpeg_path, '-i', file_path,
        '-hide_banner'
    ]
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    output = result.stderr
    
    # Ищем строку с длительностью через регулярные выражения
    duration_match = re.search(r'Duration: (\d+:\d+:\d+\.\d+)', output)
    if duration_match:
        duration_str = duration_match.group(1)
        h, m, s = map(float, duration_str.split(':'))
        duration_seconds = h * 3600 + m * 60 + s
        return duration_seconds
    else:
        raise ValueError(f"Не удалось получить длительность видео: {file_path}")

# Функция для обрезки видео
def cut_video(input_path, output_path, cut_time):
    command = [
        ffmpeg_path, '-i', input_path,  # Входной файл
        '-t', str(cut_time),         # Продолжительность после отрезания
        '-c', 'copy',                # Копируем кодеки, без перекодирования
        output_path                  # Выходной файл
    ]
    subprocess.run(command)

# Обработка всех файлов в папке input
for filename in os.listdir(input_folder):
    input_file = os.path.join(input_folder, filename)
    if os.path.isfile(input_file) and filename.lower().endswith(('.mp4', '.mov', '.avi', '.mkv')):
        try:
            # Получаем длительность видео
            video_duration = get_video_duration(input_file)
            if video_duration > cut_seconds:
                # Новый файл будет иметь длительность, уменьшенную на cut_seconds
                new_duration = video_duration - cut_seconds
                output_file = os.path.join(output_folder, f"cut_{filename}")
                
                # Обрезаем видео
                cut_video(input_file, output_file, new_duration)
                print(f'Видео {filename} обрезано до {new_duration:.2f} секунд и сохранено в {output_file}')
            else:
                print(f'Видео {filename} слишком короткое для обрезки (длительность: {video_duration:.2f} секунд)')
        except Exception as e:
            print(f"Ошибка при обработке файла {filename}: {e}")
