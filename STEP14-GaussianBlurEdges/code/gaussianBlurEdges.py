import os
import subprocess
import shutil
import configparser



# Получаем абсолютный путь до текущего скрипта
script_dir = os.path.dirname(os.path.abspath(__file__))

# Указываем пути к ffmpeg и ffprobe, если они находятся в той же папке, что и скрипт
ffmpeg_path = os.path.join(script_dir, '../../ffmpeg/ffmpeg.exe')
ffprobe_path = os.path.join(script_dir, '../../ffmpeg/ffprobe.exe')




# Чтение настроек из конфигурационного файла
config = configparser.ConfigParser()
with open( os.path.join(script_dir,'../configs/config.ini'), encoding='utf-8') as f:
    config.read_file(f)

# Извлечение настроек из файла
input_folder = os.path.join(script_dir, '../input')
temp_folder =  os.path.join(script_dir, 'temp')
temp0_folder = os.path.join(script_dir, 'temp0')
output_folder = os.path.join(script_dir, '../output')

target_width = int(config['video_settings']['target_width'])
target_height = int(config['video_settings']['target_height'])
blur_radius = int(config['video_settings']['blur_radius'])
blur_power = float(config['video_settings']['blur_power'])

ffmpeg_preset = config['ffmpeg_settings']['ffmpeg_preset']
ffmpeg_crf = int(config['ffmpeg_settings']['ffmpeg_crf'])

def clear_temp_folder(temp_path):
    """Очищаем папку temp перед сохранением финального видео"""
    if os.path.exists(temp_path):
        for filename in os.listdir(temp_path):
            file_path = os.path.join(temp_path, filename)
            if os.path.isfile(file_path):
                os.remove(file_path)
        print(f"Папка {temp_path} очищена.")

def process_video(input_path, temp_folder, temp0_folder, target_width, target_height, blur_radius, blur_power):
    """Обработка каждого видео"""
    filename = os.path.basename(input_path)
    temp_file = os.path.join(temp_folder, f"final_{filename}")  # Итоговое видео с наложением в temp

    if not os.path.exists(temp_folder):
        os.makedirs(temp_folder)
    if not os.path.exists(temp0_folder):
        os.makedirs(temp0_folder)

    # Шаг 1: Растягиваем вертикальное видео до 1920x1080 и добавляем блюр
    temp_video_path = os.path.join(temp0_folder, f'temp_{filename}')  # Путь для временного видео в папке temp0
    blur_command = [
        ffmpeg_path, '-i', input_path,
        '-vf', f"scale={target_width}:{target_height}:force_original_aspect_ratio=decrease,"
               f"pad={target_width}:{target_height}:(ow-iw)/2:(oh-ih)/2:black,"
               f"boxblur=luma_radius={blur_radius}:luma_power={blur_power}",  # Растягиваем и блюрим
        '-c:v', 'libx264', '-preset', ffmpeg_preset, '-c:a', 'copy', temp_video_path  # Сохраняем в temp0
    ]
    
    subprocess.run(blur_command, check=True)
    print(f"Промежуточное растянутое видео с блюром временно сохранено как: {temp_video_path}")

    # Шаг 2: Накладываем оригинальное видео по центру размытого фона
    # Создаем команду для наложения оригинала по центру размытого фона
    final_command = [
        ffmpeg_path, '-i', temp_video_path, '-i', input_path,
        '-filter_complex', f"[1:v]scale={target_width}:{target_height}[fg];"
                           f"[0:v][fg]overlay=(W-w)/2:(H-h)/2,"
                           f"boxblur=luma_radius={blur_radius}:luma_power={blur_power}",  # Наложение и блюр на финальное видео
        '-c:v', 'libx264', '-preset', ffmpeg_preset, '-c:a', 'copy', temp_file
    ]
    
    subprocess.run(final_command, check=True)
    print(f"Финальное видео с наложением и блюром сохранено как: {temp_file}")

    # Удаляем временный файл после финальной обработки
    os.remove(temp_video_path)
    print(f"Временный файл {temp_video_path} удален.")

def batch_process(input_folder, temp_folder, temp0_folder, target_width, target_height, blur_radius, blur_power):
    """Обработка всех видео в папке input"""
    video_files = [f for f in os.listdir(input_folder) if os.path.isfile(os.path.join(input_folder, f)) and f.lower().endswith(('.mp4', '.mov', '.avi', '.mkv'))]
    print(f"Обработка {len(video_files)} файлов в папке input.")

    # Обрабатываем видео по очереди
    for filename in video_files:
        file_path = os.path.join(input_folder, filename)
        print(f"Обработка видео: {file_path}")
        process_video(file_path, temp_folder, temp0_folder, target_width, target_height, blur_radius, blur_power)
        print(f"Видео {file_path} обработано.")

def overlay_with_background(input_folder, temp_folder, output_folder, target_width, target_height):
    """Наложение видео с фоном на оригинальные файлы и сохранение в output"""
    video_files = [f for f in os.listdir(temp_folder) if f.startswith("final_") and f.lower().endswith(('.mp4', '.mov', '.avi', '.mkv'))]
    print(f"Наложение фона на {len(video_files)} файлов в папке temp.")

    # Обрабатываем финальные видео по очереди
    for filename in video_files:
        temp_file = os.path.join(temp_folder, filename)  # Это видео из temp, которое будет фоном
        original_file = os.path.join(input_folder, filename.replace("final_", ""))  # Оригинальный файл из input
        
        if os.path.exists(original_file):
            print(f"Наложение фона {temp_file} на видео {original_file}")
            
            # Команда для наложения фона (temp_video) на оригинальное видео
            overlay_command = [
                ffmpeg_path, '-i', original_file, '-i', temp_file,
                '-filter_complex', (
                    f"[1:v]scale={target_width}:{target_height},setsar=1[bg];"
                    f"[0:v]crop=iw*{1.0}:ih*{1.0},setsar=1[vid];"
                    f"[bg][vid]overlay=(W-w)/2:(H-h)/2"
                ),
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '23',
                '-movflags', '+faststart',  # Улучшение совместимости
                os.path.join(output_folder, f"processed_{filename}")  # Сохраняем в папку output
            ]
            
            subprocess.run(overlay_command, check=True)
            print(f"Видео с наложенным фоном сохранено как: {os.path.join(output_folder, f'processed_{filename}')}")

def clear_temp_before_start(temp_folder, temp0_folder):
    """Очищаем папки temp и temp0 перед началом работы"""
    clear_temp_folder(temp_folder)
    clear_temp_folder(temp0_folder)
    print("Папки temp и temp0 очищены перед началом работы.")

if __name__ == '__main__':
    # Убедимся, что папки для временных файлов и итоговых файлов существуют
    if not os.path.exists(temp_folder):
        os.makedirs(temp_folder)
    if not os.path.exists(temp0_folder):
        os.makedirs(temp0_folder)
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    # Очистим папки temp и temp0 перед началом работы
    clear_temp_before_start(temp_folder, temp0_folder)

    # Обрабатываем все видео в папке input
    batch_process(input_folder, temp_folder, temp0_folder, target_width, target_height, blur_radius, blur_power)

    # Накладываем видео из temp на оригинальное видео и сохраняем в папку output
    overlay_with_background(input_folder, temp_folder, output_folder, target_width, target_height)

    # После завершения очистим папки temp и temp0
    clear_temp_folder(temp_folder)
    clear_temp_folder(temp0_folder)
