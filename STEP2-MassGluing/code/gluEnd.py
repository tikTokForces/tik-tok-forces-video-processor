import subprocess
import shlex
import os
import random

videos = []


# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')


# Собираем видеофайлы из папки input
for root, dirs, files in os.walk(os.path.join(script_dir, "../input")):
    for filename in files:
        videos.append(os.path.join(script_dir, "../input", filename))

# Собираем видеофайлы из папки fragment
fragments = []
for root, dirs, files in os.walk(os.path.join(script_dir, "../fragmentEnd")):
    for filename in files:
        fragments.append(os.path.join(script_dir, "../fragmentEnd", filename))

if not fragments:
    print("Не найдены файлы в папке fragment.")
    exit(1)

# Удаляем временные файлы, если они существуют
for temp_file in ["temp1.ts", "temp2.ts"]:
    if os.path.exists(temp_file):
        try:
            os.remove(temp_file)
        except Exception as e:
            print(f"Не удалось удалить временный файл {temp_file}: {e}")

# Проход по списку видео файлов
for video in videos:
    # Путь к выходному файлу (склеенному видео)
    output_file = os.path.join(script_dir, "../output", os.path.basename(video))

    # Проверяем, существует ли видеофайл
    if not os.path.exists(video):
        print(f"Файл {video} не найден.")
        continue

    # Случайный выбор видео для окончания
    ending_video = random.choice(fragments)

    try:
        # Подготовка команд для временных файлов
        cmd_temp1 = f"{ffmpeg_path} -i \"{video}\" -c copy -bsf:v h264_mp4toannexb -f mpegts temp1.ts"
        print(cmd_temp1)  # вывод подготовленной команды
        result1 = os.system(cmd_temp1)

        if result1 != 0:
            print(f"Ошибка при обработке {video}: не удалось создать temp1.ts")
            continue

        cmd_temp2 = f"{ffmpeg_path} -i \"{ending_video}\" -c copy -bsf:v h264_mp4toannexb -f mpegts temp2.ts"
        print(cmd_temp2)  # вывод подготовленной команды
        result2 = os.system(cmd_temp2)

        if result2 != 0:
            print(f"Ошибка при обработке окончания: не удалось создать temp2.ts")
            os.remove("temp1.ts")  # Удаляем временный файл, если он был создан
            continue

        # Создание списка файлов для объединения
        filelist_content = "file 'temp1.ts'\nfile 'temp2.ts'\n"

        # Запись списка файлов в файл filelist.txt
        with open('filelist.txt', 'w', encoding='utf-8') as f:
            f.write(filelist_content)

        # Команда ffmpeg для склеивания видео
        command = (
            f"{ffmpeg_path} -f concat -safe 0 -i filelist.txt -c:v copy -c:a aac \"{output_file}\""
        )

        # Выполнение команды через subprocess
        result_concat = subprocess.run(command, shell=True)

        if result_concat.returncode != 0:
            print(f"Ошибка при склеивании: не удалось создать {output_file}")
        
        print(f"Видео {video} склеено с общей концовкой: {ending_video}")

    except Exception as e:
        print(f"Произошла ошибка при обработке видео {video}: {e}")
    
    finally:
        # Удаляем временные файлы
        for temp_file in ["temp1.ts", "temp2.ts"]:
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except Exception as e:
                    print(f"Не удалось удалить временный файл {temp_file}: {e}")

print("Готово!")
