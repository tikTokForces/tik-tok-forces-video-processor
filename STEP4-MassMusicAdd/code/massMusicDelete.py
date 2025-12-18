import os
import subprocess




# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))


# Папка с видео
video_folder =  os.path.join(script_dir,'../input_video/')
output_folder = os.path.join(script_dir, '../output_video/')


# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')


# Создаем выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Получаем список всех видеофайлов в папке
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]

# Проверяем, что в папке есть видеофайлы
if not video_files:
    print("В папке с видео нет файлов.")
    exit(1)

# Обрабатываем каждое видео
for video in video_files:
    video_path = os.path.join(video_folder, video)
    
    # Указываем выходной файл (будет создан в папке output)
    output_video_path = os.path.join(output_folder, f'no_audio_{video}')
    
    # Команда для удаления звука из видео
    command = [
        ffmpeg_path, '-i', video_path, '-an',  # '-an' — это флаг для удаления аудио
        '-c:v', 'copy',  # Копируем видео без изменений
        output_video_path
    ]
    
    # Вывод команды для отладки
    print(f"Запуск команды: {' '.join(command)}")

    # Запускаем команду
    try:
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Звук удален из видео '{video}'.")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при обработке '{video}': {e}")
        print(e.stdout.decode())
        print(e.stderr.decode())

print("Обработка завершена.")
