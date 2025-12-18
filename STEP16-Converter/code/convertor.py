import os
import subprocess
import configparser





# Чтение конфигурационного файла
def read_config():
    # Получаем абсолютный путь до текущего скрипта
    script_dir = os.path.dirname(os.path.abspath(__file__))
    print("Чтение конфигурационного файла...")
    config = configparser.ConfigParser()
    config_file_path = os.path.join(script_dir, '../configs/config.ini')

    if not os.path.exists(config_file_path):
        print(f"Файл конфигурации не найден по пути: {config_file_path}")
        exit(1)

    with open(config_file_path, encoding='utf-8') as f:
        config.read_file(f)

    settings = {}

    # Общие настройки
    settings['input_directory'] = os.path.join(script_dir, '../input')
    settings['output_directory'] = os.path.join(script_dir, '../output')
    settings['output_format'] = config.get('General', 'output_format')  # Новый параметр

    # Настройки видео
    settings['target_resolution'] = config.get('VideoSettings', 'target_resolution').strip()
    settings['video_codec'] = config.get('VideoSettings', 'video_codec')
    settings['video_quality'] = config.getint('VideoSettings', 'video_quality')
    settings['video_preset'] = config.get('VideoSettings', 'video_preset')
    
    # Настройки аудио
    settings['audio_codec'] = config.get('AudioSettings', 'audio_codec')
    settings['audio_bitrate'] = config.get('AudioSettings', 'audio_bitrate')
    settings['audio_strict'] = config.get('AudioSettings', 'audio_strict')
    
    # Типы файлов для конвертации
    settings['video_extensions'] = [ext.strip() for ext in config.get('FileTypes', 'video_extensions').split(',')]
    
    print(f"Конфигурация считана: {settings}")
    return settings

# Функция для конвертации видео
def convert_video(input_file, output_file, settings):

    # Получаем абсолютный путь до текущего скрипта
    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
    ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
    ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')

    command = [
        ffmpeg_path, '-i', input_file,                # Входной файл
        '-vf', f'scale={settings["target_resolution"]}',  # Разрешение
        '-c:v', settings['video_codec'],           # Видео кодек
        '-crf', str(settings['video_quality']),    # Контроль качества
        '-preset', settings['video_preset'],       # Пресет кодирования
        '-c:a', settings['audio_codec'],           # Аудио кодек
        '-b:a', settings['audio_bitrate'],         # Аудио битрейт
        '-strict', settings['audio_strict'],       # Экспериментальные кодеки
        output_file                               # Выходной файл
    ]
    
    print(f"Запуск команды: {' '.join(command)}")
    
    try:
        subprocess.run(command, check=True)
        print(f"Конвертация завершена: {output_file}")
    except subprocess.CalledProcessError as e:
        print(f"Ошибка при конвертации файла {input_file}: {e}")

# Функция для массового конвертирования всех видео в директории
def batch_convert(input_dir, output_dir, settings):
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # Печатаем содержимое директории для отладки
    print(f"Файлы в папке {input_dir}: {os.listdir(input_dir)}")

    for filename in os.listdir(input_dir):
        input_file = os.path.join(input_dir, filename)
        # Проверяем, является ли файл видеофайлом с нужным расширением
        if os.path.isfile(input_file) and any(filename.lower().endswith(ext) for ext in settings['video_extensions']):
            print(f"Обрабатываем файл: {filename}")
            # Формируем имя для выходного файла с учетом формата, который указан в конфиге
            output_file = os.path.join(output_dir, os.path.splitext(filename)[0] + f"_{settings['target_resolution']}{settings['output_format']}")
            
            # Конвертируем видео
            convert_video(input_file, output_file, settings)

# Основная функция
if __name__ == "__main__":
    # Чтение настроек из конфигурационного файла
    settings = read_config()
    
    # Запуск массового конвертирования
    batch_convert(settings['input_directory'], settings['output_directory'], settings)
