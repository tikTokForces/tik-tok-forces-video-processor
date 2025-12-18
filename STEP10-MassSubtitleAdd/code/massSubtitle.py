import os
import subprocess
import speech_recognition as sr
import configparser


# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')

# Чтение конфигурации
config = configparser.ConfigParser()
with open( os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Папки для входных, временных и выходных видео
input_folder = '../input_video/'
temp_folder =  'temp/'
output_folder = '../output_video/'


os.makedirs(output_folder, exist_ok=True)
os.makedirs(temp_folder, exist_ok=True)

# Параметры ffmpeg
audio_codec = config['ffmpeg']['audio_codec']
audio_sample_rate = config.getint('ffmpeg', 'audio_sample_rate')
video_extensions = tuple(config['ffmpeg']['video_extensions'].split(', '))

# Параметры распознавания речи
language = config['transcription']['language']
words_per_minute = config.getint('transcription', 'words_per_minute')
segment_size = config.getint('transcription', 'segment_size')

# Параметры для создания субтитров
subtitles_format = config['video_output']['subtitles_format']

# Очистка временной папки перед началом работы
def clear_temp_folder():
    for file_name in os.listdir(temp_folder):
        file_path = os.path.join(temp_folder, file_name)
        if os.path.isdir(file_path):
            # Удаляем директории, если они есть
            os.rmdir(file_path)
        else:
            # Удаляем файлы
            os.remove(file_path)

# Функция для извлечения аудио из видео
def extract_audio(video_path):
    audio_path = os.path.join(temp_folder, f"{os.path.splitext(os.path.basename(video_path))[0]}.wav")
    command = [ffmpeg_path, '-y', '-i', video_path, '-acodec', audio_codec, '-ar', str(audio_sample_rate), audio_path]
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        print(f"Ошибка при извлечении аудио: {result.stderr.decode()}")
    return audio_path

# Функция для распознавания речи из аудио
def transcribe_audio(audio_path):
    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(audio_path) as source:
            audio_data = recognizer.record(source)
            text = recognizer.recognize_google(audio_data, language=language)
            return text
    except sr.UnknownValueError:
        print(f"Не удалось распознать аудио из файла: {audio_path}")
        return ""
    except sr.RequestError as e:
        print(f"Ошибка при запросе к сервису Google Speech Recognition: {e}")
        return ""

# Функция для создания субтитров с динамическими временными метками
def create_subtitles(segments, words_per_minute=150, start_time=0):
    subtitles = []
    sentence_idx = 0
    words_count = 0  # Считаем количество слов в видео

    # Расчет продолжительности для каждого сегмента
    for segment in segments:
        words_in_segment = len(segment.split())  # Считаем количество слов в сегменте
        time_for_segment = words_in_segment / words_per_minute * 60  # Время для сегмента в секундах

        # Начальное и конечное время для текущего сегмента
        start_sec = int(start_time)
        start_ms = int((start_time * 1000) % 1000)

        end_time = start_time + time_for_segment
        end_sec = int(end_time) + 2
        end_ms = int((end_time * 1000) % 1000)

        # Форматируем субтитры в нужном формате
        subtitles.append(
            f"{sentence_idx + 1}\n"
            f"00:00:{start_sec:02d},000 --> 00:00:{end_sec:02d},000\n"
            f"{segment}\n\n"
        )

        start_time = end_time  # Обновляем время для следующего сегмента
        sentence_idx += 1

    return subtitles

# Основной процесс
video_files = [f for f in os.listdir(input_folder) if f.lower().endswith(video_extensions)]
if not video_files:
    print("Не найдено видеофайлов в папке.")
else:
    # Очистка временной папки перед началом работы
    clear_temp_folder()

    for video_file in video_files:
        input_path = os.path.join(input_folder, video_file)
        print(f"Обработка видео: {input_path}")

        # Извлечение аудио из видео
        audio_path = extract_audio(input_path)
        print(f"Извлечено аудио: {audio_path}")

        if os.path.exists(audio_path):
            subtitles = transcribe_audio(audio_path)
            if subtitles:
                print(f"Распознанные субтитры: {subtitles}")

                # Разбиваем текст на сегменты (по 7 слов)
                segments = subtitles.split()  # Разбиваем на слова
                segments = [' '.join(segments[i:i+segment_size]) for i in range(0, len(segments), segment_size)]  # Разбиение текста на части

                # Создание субтитров с временными метками
                subtitle_file = os.path.join(temp_folder, f"{os.path.splitext(video_file)[0]}.{subtitles_format}")
                subtitles_content = create_subtitles(segments)

                # Сохраняем субтитры в файл
                with open(subtitle_file, 'w', encoding='utf-8') as f:
                    f.writelines(subtitles_content)

                # Проверка существования файла субтитров
                if os.path.exists(subtitle_file):
                    print(f"Файл субтитров успешно создан: {subtitle_file}")

                    # Объединение видео с субтитрами
                    output_video_path = os.path.join(output_folder, f"{os.path.splitext(video_file)[0]}_with_subs.mp4")
                    command = [ffmpeg_path, '-i', input_path, '-vf', f"subtitles='{subtitle_file}'", output_video_path]
                    print(f"Команда для объединения: {' '.join(command)}")
                    result = subprocess.run(command, capture_output=True)
                    if result.returncode != 0:
                        print(f"Ошибка при создании видео с субтитрами: {result.stderr.decode()}")
                    else:
                        print(f"Создано видео с субтитрами: {output_video_path}")
                else:
                    print(f"Файл субтитров не найден: {subtitle_file}")
            else:
                print(f"Не удалось создать субтитры для {video_file}")

            # Удаление временного аудиофайла и субтитров
            os.remove(audio_path)
            if os.path.exists(subtitle_file):
                os.remove(subtitle_file)
        else:
            print(f"Не удалось извлечь аудио для {video_file}")

    # Очистка временной папки после завершения обработки
    clear_temp_folder()

print("Обработка завершена.")
