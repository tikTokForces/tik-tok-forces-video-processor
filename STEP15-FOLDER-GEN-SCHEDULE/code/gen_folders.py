import os
import shutil
import configparser
from datetime import datetime, timedelta

# Получаем абсолютные пути к папкам с видео, музыкой и выходными файлами
script_dir = os.path.dirname(os.path.abspath(__file__))  # Директория текущего скрипта

# Чтение конфигурации
config = configparser.ConfigParser()

# Путь к конфигурационному файлу
config_path = os.path.join(script_dir, '../configs/config.ini')

# Проверка существования конфигурационного файла
if not os.path.exists(config_path):
    print(f"Ошибка: конфигурационный файл не найден по пути {config_path}")
    exit(1)

config.read(config_path)

# Получаем количество видео в одной папке и количество дней для организации из конфигурации
try:
    count_video_in_one_folder = int(config['Settings']['count_video_in_one_folder'])
    count_days = int(config['Settings']['count_days'])
except KeyError as e:
    print(f"Ошибка: Не найден параметр в конфигурации: {e}")
    exit(1)

# Определяем текущую дату для date_from
date_from = datetime.today()  # Текущая дата

# Определяем дату окончания на основе параметра count_days
date_to = date_from + timedelta(days=count_days)  # Через count_days от сегодняшнего дня

# Выводим полученные значения для проверки
print(f"Дата начала: {date_from.strftime('%Y-%m-%d')}")
print(f"Дата окончания: {date_to.strftime('%Y-%m-%d')}")

input_folder = os.path.join(script_dir, '../input')
output_folder = os.path.join(script_dir, '../output')


# Создание папок по датам и фасовка видео
def organize_videos():
    current_date = date_from
    video_files = [f for f in os.listdir(input_folder) if f.endswith(('.mp4', '.avi', '.mov'))]
    
    if not video_files:
        print("Нет видеофайлов для обработки.")
        return

    video_count = 0
    folder_index = 0

    while current_date <= date_to:
        # Создание папки для текущей даты
        date_folder = os.path.join(output_folder, current_date.strftime('%Y-%m-%d'))
        os.makedirs(date_folder, exist_ok=True)

        # Копирование видео в папку
        for _ in range(count_video_in_one_folder):
            if video_count < len(video_files):
                video_file = video_files[video_count]
                shutil.copy(os.path.join(input_folder, video_file), date_folder)
                video_count += 1
            else:
                break
        
        # Переход к следующему дню
        current_date += timedelta(days=1)

    print("Видео успешно организованы по папкам.")
   

if __name__ == "__main__":
    organize_videos()
