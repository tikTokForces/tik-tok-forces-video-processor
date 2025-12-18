import os
import random
import subprocess
import configparser

# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')

# Загружаем конфигурационный файл
config = configparser.ConfigParser()
with open(os.path.join(script_dir, '../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Параметры конфигурации
fonts_folder = '../fonts/'  # Папка с шрифтами
default_font_size = config.getint('fonts', 'default_font_size')
font_color = config.get('fonts', 'font_color')
enable_animation = config.get('fonts', 'enable_animation').lower() == 'yes'
text_file = '../texts/texts.txt'  # Путь к файлу с текстами

# Папки с видео и выходными файлами
video_folder = os.path.join(script_dir, '../input_video/')
output_folder = os.path.join(script_dir, '../output_video/')

# Создаем выходную папку, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Получаем списки видео
video_files = [f for f in os.listdir(video_folder) if f.endswith(('.mp4', '.mkv', '.avi'))]

# Проверяем, что есть видео
if not video_files:
    print("В папке с видео нет файлов.")
    exit(1)

# Получаем списки шрифтов (TTF и OTF)
font_files = [f for f in os.listdir(fonts_folder) if f.endswith(('.ttf', '.otf'))]

# Проверяем, что есть шрифты
if not font_files:
    print("В папке со шрифтами нет файлов.")
    exit(1)

# Считываем тексты из файла
if not os.path.exists(text_file):
    print("Файл с текстами не найден.")
    exit(1)

with open(text_file, 'r', encoding='utf-8') as f:
    texts = [line.strip() for line in f if line.strip()]

# Проверяем, что есть тексты
if not texts:
    print("Файл с текстами пуст.")
    exit(1)

# Обрабатываем каждое видео
for video in video_files:
    video_path = os.path.join(video_folder, video)
    # Случайно выбираем текст
    text = random.choice(texts)
    
    # Случайно выбираем шрифт
    font_file = random.choice(font_files)
    font_path = os.path.join(fonts_folder, font_file)

    # Указываем выходной файл
    output_video_path = os.path.join(output_folder, f'output_{video}')

    # Формируем команду для добавления текста с заметной анимацией
    if enable_animation:
        # Увеличим амплитуду и частоту
        animation = "x=(w-text_w)/2 + 15*sin(10*t):y=(h-text_h)/2 + 15*sin(10*t)"
    else:
        animation = "x=(w-text_w)/2:y=(h-text_h)/2"

    command = [
        ffmpeg_path, '-i', video_path, '-vf',
        f"drawtext=fontfile='{font_path}':text='{text}':fontcolor={font_color}:fontsize={default_font_size}:{animation}:enable='between(t,0,5)':alpha='if(between(t,0,1),t/1,if(between(t,4,5),(5-t)/1,1))'",
        '-c:a', 'copy', output_video_path
    ]

    # Вывод команды для отладки
    print(f"Запуск команды: {' '.join(command)}")

    # Запускаем команду
    try:
        result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Добавлен текст '{text}' с шрифтом '{font_file}' к видео '{video}'.")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при обработке '{video}': {e}")
        print(e.stdout.decode())
        print(e.stderr.decode())
    except Exception as e:
        print(f"Неизвестная ошибка при обработке {video}: {e}")

print("Обработка завершена.")
