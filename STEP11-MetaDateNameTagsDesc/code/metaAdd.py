import os
import subprocess
import configparser


# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')


# Чтение конфигурации из файла
config = configparser.ConfigParser()
# Открываем файл вручную с нужной кодировкой
with open(os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as config_file:
    config.read_file(config_file)

# Папка с видео
input_folder = os.path.join(script_dir, '../input')
output_folder = os.path.join(script_dir, '../output')


# Параметры для добавления из конфигурации
metadata = {
    'title': config['metadata']['title'],
    'description': config['metadata']['description'],
    'comment': config['metadata']['comment'],
    'tags': config['metadata']['tags'],
    'artist': config['metadata']['artist'],
    'album': config['metadata']['album'],
    'genre': config['metadata']['genre'],
    'copyright': config['metadata']['copyright'],
    'date': config['metadata']['date'],
    'language': config['metadata']['language'],
    'track': config['metadata']['track'],
    'owner': config['metadata']['owner'],
    'computer': config['metadata']['computer'],
    'producer': config['metadata']['producer'],
    'director': config['metadata']['director'],
    'performer': config['metadata']['performer'],
    'category': config['metadata']['category'],
    'location': config['metadata']['location'],
    'rating': config['metadata']['rating'],
}

# Создание выходной папки, если она не существует
os.makedirs(output_folder, exist_ok=True)

# Проход по всем файлам в папке input
for filename in os.listdir(input_folder):
    if filename.endswith('.mp4'):  # или любой другой формат видео
        input_file = os.path.join(input_folder, filename)
        output_file = os.path.join(output_folder, f'modified_{filename}')

        # Формирование команды для ffmpeg
        command = [
            ffmpeg_path,
            '-i', input_file,
            '-metadata', f'title={metadata["title"]}',
            '-metadata', f'description={metadata["description"]}',
            '-metadata', f'comment={metadata["comment"]}',
            '-metadata', f'tags={metadata["tags"]}',
            '-metadata', f'artist={metadata["artist"]}',
            '-metadata', f'album={metadata["album"]}',
            '-metadata', f'genre={metadata["genre"]}',
            '-metadata', f'copyright={metadata["copyright"]}',
            '-metadata', f'date={metadata["date"]}',
            '-metadata', f'language={metadata["language"]}',
            '-metadata', f'track={metadata["track"]}',
            '-metadata', f'owner={metadata["owner"]}',
            '-metadata', f'computer={metadata["computer"]}',
            '-metadata', f'producer={metadata["producer"]}',
            '-metadata', f'director={metadata["director"]}',
            '-metadata', f'performer={metadata["performer"]}',
            '-metadata', f'category={metadata["category"]}',
            '-metadata', f'location={metadata["location"]}',
            '-metadata', f'rating={metadata["rating"]}',
            '-c', 'copy',  # Копируем поток без перекодирования
            output_file
        ]

        # Выполнение команды
        subprocess.run(command)

print("Обработка завершена!")
