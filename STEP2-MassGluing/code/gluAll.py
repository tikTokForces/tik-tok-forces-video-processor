import subprocess
import os

# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')

# Собираем видеофайлы из папки input
videos = []
for root, dirs, files in os.walk(os.path.join(script_dir, "../input")):
    for filename in files:
        if filename.endswith(('.mp4', '.avi', '.mov', '.mkv')):  # добавьте нужные расширения
            videos.append(os.path.join(root, filename))

if not videos:
    print("Не найдены видеофайлы в папке input.")
    exit(1)

# Удаляем временные файлы, если они существуют
for temp_file in ["filelist.txt"]:
    if os.path.exists(temp_file):
        try:
            os.remove(temp_file)
        except Exception as e:
            print(f"Не удалось удалить временный файл {temp_file}: {e}")

# Создание списка файлов для объединения
with open('filelist.txt', 'w', encoding='utf-8') as f:
    for video in videos:
        f.write(f"file '{video}'\n")

# Путь к выходному файлу (склеенное видео)
output_file = os.path.join(script_dir, "../output", "merged_video.mp4")

# Команда для склеивания видео
command = (
    f"{ffmpeg_path} -f concat -safe 0 -i filelist.txt -c:v copy -c:a aac {output_file}"
)

# Выполнение команды через subprocess
result_concat = subprocess.run(command, shell=True)

if result_concat.returncode != 0:
    print(f"Ошибка при склеивании: не удалось создать {output_file}")
else:
    print(f"Видео успешно склеено в файл: {output_file}")

# Удаляем временные файлы
if os.path.exists("filelist.txt"):
    os.remove("filelist.txt")

print("Готово!")
