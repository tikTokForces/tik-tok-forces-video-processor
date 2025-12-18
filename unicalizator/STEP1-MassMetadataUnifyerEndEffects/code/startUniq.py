# -*- coding: utf-8 -*-

from PIL import Image
from PIL import ImageOps
from datetime import datetime
import os
import time
import configparser
import random
import requests
import subprocess
from pathlib import Path
import shutil
import json
import ast
import logging







class ImagesAndVideoMassUniq():

    def __init__(self):
        self.config = configparser.ConfigParser()
        self.overrides = {}
        # читаємо config.ini з цієї ж папки, де файл
        self.script_dir = Path(__file__).resolve().parent
        self.project_root = self.script_dir.parent
        self.input_image_dir = (self.project_root / "input_image").resolve()
        self.input_video_dir = (self.project_root / "input_video").resolve()
        self.output_image_dir = (self.project_root / "output_image").resolve()
        self.output_video_dir = (self.project_root / "output_video").resolve()
        self.configs_dir = (self.project_root / "configs").resolve()

        # Ensure directories exist
        for directory in [
            self.input_image_dir,
            self.input_video_dir,
            self.output_image_dir,
            self.output_video_dir,
            self.configs_dir,
        ]:
            directory.mkdir(parents=True, exist_ok=True)

        self.config.read(self.script_dir / "config.ini", encoding="utf-8")

        # macOS: використовуємо системні ffmpeg/ffprobe
        self.ffmpeg_path = self._find_tool("ffmpeg")
        self.ffprobe_path = self._find_tool("ffprobe")

        # Logging setup
        self.logger = logging.getLogger("massuniq")
        self.logger.setLevel(logging.INFO)
        log_file = self.output_video_dir / "process_log.jsonl"
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fmt = logging.Formatter('%(message)s')
        fh.setFormatter(fmt)
        if not any(isinstance(h, logging.FileHandler) and getattr(h, 'baseFilename', None) == str(log_file) for h in self.logger.handlers):
            self.logger.addHandler(fh)

        # In-memory reports storage for API responses
        self.reports = []

    def _sanitize_tmix_frames(self, frames_value: str) -> str:
        try:
            frames_float = float(str(frames_value).strip())
            frames_int = int(round(frames_float))
            if frames_int < 1:
                frames_int = 1
            if frames_int > 1024:
                frames_int = 1024
            return str(frames_int)
        except Exception:
            return "1"

    def _format_speed_video_for_setpts(self, speed_value, original_raw_value) -> str:
        """Convert a desired speed multiplier into setpts format.

        Frontend sends multiplier m (e.g., 2.0 means 2x faster, 0.5 means 2x slower).
        setpts expects the inverse: setpts = (1/m) * PTS.

        If the value already includes *PTS, return as-is (treated as explicit setpts).
        """
        speed_str = str(speed_value).strip()
        original_str = str(original_raw_value).strip()

        # If explicit setpts provided, keep it
        if "*PTS" in speed_str:
            return speed_str
        if "*PTS" in original_str:
            return original_str

        # Treat input as multiplier m, compute inverse 1/m
        try:
            m = float(speed_str)
            if m <= 0:
                return "1.0*PTS"
            inv = 1.0 / m
            return f"{inv:.6f}*PTS".rstrip('0').rstrip('.') + "*PTS" if not "*PTS" in f"{inv:.6f}*PTS" else f"{inv:.6f}*PTS"
        except Exception:
            return "1.0*PTS"

    def _format_atempo_chain(self, speed_audio_value) -> str:
        """Return an atempo chain string that stays within [0.5, 2.0] per filter.
        Example: 4.0 -> "atempo=2.0,atempo=2.0"; 0.25 -> "atempo=0.5,atempo=0.5"
        """
        try:
            target = float(str(speed_audio_value).strip())
        except Exception:
            return "atempo=1.0"

        filters = []
        # Handle very slow speeds (< 0.5)
        while target < 0.5:
            filters.append("atempo=0.5")
            target /= 0.5
        # Handle very fast speeds (> 2.0)
        while target > 2.0:
            filters.append("atempo=2.0")
            target /= 2.0
        # Final factor within [0.5, 2.0]
        if target < 0.5:
            target = 0.5
        if target > 2.0:
            target = 2.0
        filters.append(f"atempo={target:.3f}".rstrip('0').rstrip('.'))
        return ",".join(filters)

    def _find_tool(self, cmd: str) -> str:
        # 1) PATH
        p = shutil.which(cmd)
        if p:
            return p
        # 2) Типові шляхи Homebrew
        for c in (f"/opt/homebrew/bin/{cmd}", f"/usr/local/bin/{cmd}"):
            if os.path.isfile(c) and os.access(c, os.X_OK):
                return c
        raise RuntimeError(
            f"Не знайдено `{cmd}`. Встанови: `brew install ffmpeg`, або додай у PATH."
        )

    def set_overrides(self, overrides: dict):
        # Store external parameters passed from API
        self.overrides = overrides or {}
        
        # Log received overrides for debugging
        print(f"🔧 Received {len(self.overrides)} overrides from API:")
        for key, value in list(self.overrides.items())[:10]:  # Show first 10
            if isinstance(value, dict):
                print(f"   {key}: {value} (range dict)")
            else:
                print(f"   {key}: {value}")
        if len(self.overrides) > 10:
            print(f"   ... and {len(self.overrides) - 10} more")
        
        # Apply custom paths if provided
        if 'output_path' in self.overrides and self.overrides['output_path']:
            custom_output = Path(self.overrides['output_path']).expanduser().resolve()
            custom_output.mkdir(parents=True, exist_ok=True)
            self.output_video_dir = custom_output
            print(f"✅ Using custom output directory: {self.output_video_dir}")
        
        if 'video_path' in self.overrides and self.overrides['video_path']:
            # For single video mode, store the custom video path
            self.custom_video_path = Path(self.overrides['video_path']).expanduser().resolve()
            print(f"✅ Using custom video path: {self.custom_video_path}")

    def _get_config_or_override(self, cfg, section: str, key: str):
        # Look up value from overrides first, then from config file
        if key in self.overrides and self.overrides[key] is not None:
            # Return the original value if it's a dict/list (range parameters)
            # Otherwise convert to string for consistency with config file values
            value = self.overrides[key]
            if isinstance(value, (dict, list)):
                return value
            return str(value)
        # Fallback to config file
        config_value = cfg.get(section, key)
        return config_value

    def _compute_param(self, raw_value, total_count, video_number, default_unit="", round_default=True):
        """Compute param value from JSON range object or return as-is.

        Supports JSON like {"min": 6000, "max": 8000, "unit": "k", "round": true}
        or {"from": 30, "to": 50} for backwards compatibility with frontend.
        Formula: min + (max - min) / count * video_number
        """
        # If raw_value is already a dict/list (from frontend overrides), handle it directly
        if isinstance(raw_value, dict):
            obj = raw_value
            # Support both "min/max" and "from/to" formats
            if (("min" in obj and "max" in obj) or ("from" in obj and "to" in obj)):
                min_val = obj.get("min") or obj.get("from")
                max_val = obj.get("max") or obj.get("to")
                
                # Extract numeric value and unit from strings like "30k"
                def parse_with_unit(val):
                    val_str = str(val)
                    if 'k' in val_str.lower():
                        num = val_str.lower().replace('k', '').strip()
                        return float(num), 'k'
                    return float(val), ''
                
                min_v, min_unit = parse_with_unit(min_val)
                max_v, max_unit = parse_with_unit(max_val)
                if float(total_count) == 0:
                    value = min_v
                else:
                    step = (max_v - min_v) / float(total_count)
                    value = min_v + step * float(video_number)
                detected_unit = min_unit or max_unit
                unit = str(obj.get("unit", detected_unit or default_unit))
                should_round = obj.get("round", round_default)
                if should_round:
                    value_str = str(int(round(value)))
                else:
                    value_str = f"{value:.2f}"
                result = f"{value_str}{unit}"
                # Debug logging for range parameters
                if video_number <= 2:  # Only log first 2 videos to avoid spam
                    print(f"      📊 Range param: {min_val}→{max_val}, video {video_number}/{total_count} → {result} (step={step:.3f})")
                return result
            # If it's a dict but not a range, convert to string and continue with normal flow
            return str(raw_value)
        
        try:
            raw_str = str(raw_value).strip()
            # First try JSON strictly (after normalizing quotes/booleans)
            normalized = (
                raw_str
                .replace("'", '"')
                .replace(" True", " true")
                .replace(" False", " false")
                .replace(":True", ":true")
                .replace(": False", ": false")
                .replace(" None", " null")
                .replace(":None", ":null")
            )
            obj = json.loads(normalized)
            # Support both "min/max" and "from/to" formats
            if isinstance(obj, dict) and (("min" in obj and "max" in obj) or ("from" in obj and "to" in obj)):
                # Use min/max or from/to depending on what's available
                min_val = obj.get("min") or obj.get("from")
                max_val = obj.get("max") or obj.get("to")
                
                # Extract numeric value and unit from strings like "30k"
                def parse_with_unit(val):
                    val_str = str(val)
                    # Try to extract number from strings like "30k", "50k"
                    if 'k' in val_str.lower():
                        num = val_str.lower().replace('k', '').strip()
                        return float(num), 'k'
                    return float(val), ''
                
                min_v, min_unit = parse_with_unit(min_val)
                max_v, max_unit = parse_with_unit(max_val)
                # Avoid division by zero
                if float(total_count) == 0:
                    value = min_v
                else:
                    step = (max_v - min_v) / float(total_count)
                    value = min_v + step * float(video_number)
                # Use extracted unit or fall back to provided/default
                detected_unit = min_unit or max_unit
                unit = str(obj.get("unit", detected_unit or default_unit))
                should_round = obj.get("round", round_default)
                if should_round:
                    value_str = str(int(round(value)))
                else:
                    value_str = f"{value:.2f}"
                return f"{value_str}{unit}"
        except Exception:
            # Try safe Python literal parsing as a fallback
            try:
                lit = ast.literal_eval(str(raw_value))
                # Support both "min/max" and "from/to" formats
                if isinstance(lit, dict) and (("min" in lit and "max" in lit) or ("from" in lit and "to" in lit)):
                    min_val = lit.get("min") or lit.get("from")
                    max_val = lit.get("max") or lit.get("to")
                    
                    # Extract numeric value and unit from strings like "30k"
                    def parse_with_unit(val):
                        val_str = str(val)
                        if 'k' in val_str.lower():
                            num = val_str.lower().replace('k', '').strip()
                            return float(num), 'k'
                        return float(val), ''
                    
                    min_v, min_unit = parse_with_unit(min_val)
                    max_v, max_unit = parse_with_unit(max_val)
                    if float(total_count) == 0:
                        value = min_v
                    else:
                        step = (max_v - min_v) / float(total_count)
                        value = min_v + step * float(video_number)
                    # Use extracted unit or fall back to provided/default
                    detected_unit = min_unit or max_unit
                    unit = str(lit.get("unit", detected_unit or default_unit))
                    should_round = lit.get("round", True)
                    if should_round:
                        value_str = str(int(round(value)))
                    else:
                        value_str = f"{value:.2f}"
                    return f"{value_str}{unit}"
            except Exception:
                pass
        return str(raw_value)

    def autoCreateFolders(self):
        pass

    def start(self, mode, count):
        if mode == "massImagesUniq":
            print("Начинаем уникализировать картинки")
            self.UniqMassImages(count)
        if mode == "massVideosUniq":
            print(count)
            print("Запускаем массовую уникализацию")
            self.editVideoMassUniq(count)
        if mode == "editVideoMassUniqFromOneVideo":
            print("Запускаем массовую уникализацию из одного видео много разных")
            self.editVideoMassUniqFromOneVideo(count)

    def UniqMassImages(self, count):
        list_image = []

        config = configparser.ConfigParser()
        config.read(self.configs_dir / "image-config.ini", encoding="utf-8")

        for _, _, files in os.walk(self.input_image_dir):
            for name in files:
                list_image.append(name)

        for img in list_image:
            try:
                im = Image.open(self.input_image_dir / img)
                configSet = "configuration-set-image-options"

                gradus = config.get(configSet, "gradus")
                x = config.get(configSet, "width")
                y = config.get(configSet, "height")
                border = config.get(configSet, "border")
                borger_color_r = config.get(configSet, "borger_color_r")
                borger_color_g = config.get(configSet, "borger_color_g")
                borger_color_b = config.get(configSet, "borger_color_b")
                stat_flip_LR = config.get(configSet, "flip_LR")
                stat_flip_TB = config.get(configSet, "flip_TB")
                format = config.get(configSet, "format")
                random_config = config.get(configSet, "random_config")
                delete_input = config.get(configSet, "delete_input")

                if stat_flip_LR == "True":
                    im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

                if stat_flip_TB == "True":
                    im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

                im_rotate = im.rotate(int(gradus))
                new_image = im_rotate.resize((int(x), int(y)))
                new_image = ImageOps.expand(new_image, border=int(border), fill=(int(borger_color_r), int(borger_color_g), int(borger_color_b)))
                output_path = self.output_image_dir / f"{Path(img).stem}{format}"
                new_image.save(output_path)

                if delete_input == "True":
                    pass

            except Exception as e:
                print(f"Ошибка при обработке изображения {img}: {e}")
                continue  # продолжаем обработку следующих изображений


    def editVideoMassUniq(self, count):
        list_video = []

        config = configparser.ConfigParser()
        config.read(self.configs_dir / "video_mass_uniq_config.ini", encoding="utf-8")

        for _, _, files in os.walk(self.input_video_dir):
            for name in files:
                list_video.append(name)

        for idx, video in enumerate(list_video, start=1):
            try:
                configSet = "configuration-set-video-options_0" 
                fps_raw = self._get_config_or_override(config, configSet, "fps")
                metadata = self._get_config_or_override(config, configSet, "metadata")
                scale = self._get_config_or_override(config, configSet, "scale")
                crop = self._get_config_or_override(config, configSet, "crop")
                width_height = self._get_config_or_override(config, configSet, "width_height")
                bit_m_audio_raw = self._get_config_or_override(config, configSet, "bit_m_audio")
                bit_m_video_raw = self._get_config_or_override(config, configSet, "bit_m_video")
                crop_width_raw = self._get_config_or_override(config, configSet, "crop_width")
                crop_height_raw = self._get_config_or_override(config, configSet, "crop_height")
                fade = self._get_config_or_override(config, configSet, "fade")
                vibrance_raw = self._get_config_or_override(config, configSet, "vibrance")
                gamma_weight_raw = self._get_config_or_override(config, configSet, "gamma_weight")
                gamma_r_raw = self._get_config_or_override(config, configSet, "gamma_r")
                gamma_g_raw = self._get_config_or_override(config, configSet, "gamma_g")
                gamma_b_raw = self._get_config_or_override(config, configSet, "gamma_b")
                gamma_raw = self._get_config_or_override(config, configSet, "gamma")
                saturation_raw = self._get_config_or_override(config, configSet, "saturation")
                contrast_raw = self._get_config_or_override(config, configSet, "contrast")
                eq_raw = self._get_config_or_override(config, configSet, "eq")
                rotate_raw = self._get_config_or_override(config, configSet, "rotate")
                speed_audio_raw = self._get_config_or_override(config, configSet, "speed_audio")
                speed_video_raw = self._get_config_or_override(config, configSet, "speed_video")
                output = self._get_config_or_override(config, configSet, "output")
                delete_input = self._get_config_or_override(config, configSet, "delete_input")
                random_config = self._get_config_or_override(config, configSet, "random_config")
                mirror_horizontally = self._get_config_or_override(config, configSet, "mirror_horizontally")
                mirror_vertically = self._get_config_or_override(config, configSet, "mirror_vertically")
                gblur_raw = self._get_config_or_override(config, configSet, "gblur")
                tmix_frames_raw = self._get_config_or_override(config, configSet, "tmix_frames")
                noise_raw = self._get_config_or_override(config, configSet, "noise")

                if random_config == "True":
                    pass

                # Compute per-video values if JSON ranges are provided
                total_count = int(count)
                video_number = int(idx)
                # Compute for all numeric-like params
                fps = self._compute_param(fps_raw, total_count, video_number)
                bit_m_video = self._compute_param(bit_m_video_raw, total_count, video_number)
                bit_m_audio = self._compute_param(bit_m_audio_raw, total_count, video_number)
                crop_width = self._compute_param(crop_width_raw, total_count, video_number)
                crop_height = self._compute_param(crop_height_raw, total_count, video_number)
                vibrance = self._compute_param(vibrance_raw, total_count, video_number)
                gamma_weight = self._compute_param(gamma_weight_raw, total_count, video_number)
                gamma_r = self._compute_param(gamma_r_raw, total_count, video_number)
                gamma_g = self._compute_param(gamma_g_raw, total_count, video_number)
                gamma_b = self._compute_param(gamma_b_raw, total_count, video_number)
                gamma = self._compute_param(gamma_raw, total_count, video_number)
                saturation = self._compute_param(saturation_raw, total_count, video_number)
                contrast = self._compute_param(contrast_raw, total_count, video_number)
                eq = self._compute_param(eq_raw, total_count, video_number)
                rotate = self._compute_param(rotate_raw, total_count, video_number)
                gblur = self._compute_param(gblur_raw, total_count, video_number)
                tmix_frames = self._compute_param(tmix_frames_raw, total_count, video_number)
                tmix_frames = self._sanitize_tmix_frames(tmix_frames)
                noise = self._compute_param(noise_raw, total_count, video_number)
                speed_audio = self._compute_param(speed_audio_raw, total_count, video_number, round_default=False)
                # Compute and format speed_video for setpts filter
                computed_speed_video = self._compute_param(speed_video_raw, total_count, video_number, round_default=False)
                speed_video = self._format_speed_video_for_setpts(computed_speed_video, speed_video_raw)

                out_path = str(self.output_video_dir / f"{Path(video).stem}{output}")
                report = {
                    "mode": "massVideosUniq",
                    "input": str(self.input_video_dir / video),
                    "output": out_path,
                    "config_section": configSet,
                    "parameters": {
                        "fps": fps,
                        "metadata": metadata,
                        "scale": scale,
                        "crop": crop,
                        "width_height": width_height,
                        "bit_m_audio": bit_m_audio,
                        "bit_m_video": bit_m_video,
                        "crop_width": crop_width,
                        "crop_height": crop_height,
                        "fade": fade,
                        "vibrance": vibrance,
                        "gamma_weight": gamma_weight,
                        "gamma_r": gamma_r,
                        "gamma_g": gamma_g,
                        "gamma_b": gamma_b,
                        "gamma": gamma,
                        "saturation": saturation,
                        "contrast": contrast,
                        "eq": eq,
                        "rotate": rotate,
                        "speed_audio": speed_audio,
                        "speed_video": speed_video,
                        "mirror_horizontally": mirror_horizontally,
                        "mirror_vertically": mirror_vertically,
                        "gblur": gblur,
                        "tmix_frames": tmix_frames,
                        "noise": noise,
                    }
                }
                self.reports.append(report)
                try:
                    self.logger.info(json.dumps(report, ensure_ascii=False))
                except Exception:
                    pass

                subprocess.call([
                    self.ffmpeg_path,  # ffmpeg program which runs
                    "-i", str(self.input_video_dir / video),  # input video
                    "-map_metadata", metadata,  # delete metadata
                    "-r", fps,  # set FPS
                    "-b:v", bit_m_video,  # set video bitrate
                    "-b:a", bit_m_audio,  # set audio bitrate
                    "-vf", f"fade={fade}," + 
                        f"eq=brightness={eq}," +
                        f"scale={scale}," + 
                        f"crop={crop}," +
                        f"gblur=sigma={gblur}," +
                        f"tmix=frames={tmix_frames}:weights=1 1 1 1 1 1 1," +
                        f"noise=alls={noise}:allf=t," +
                        f"crop=in_w-{crop_width}:in_h-{crop_height}," +
                        f"eq=gamma_weight={gamma_weight}," +
                        f"eq=gamma_b={gamma_b}," +
                        f"eq=gamma_g={gamma_g}," +
                        f"eq=gamma_r={gamma_r}," +
                        f"eq=gamma={gamma}," +
                        f"eq=saturation={saturation}," +
                        f"eq=contrast={contrast}," +
                        f"rotate={rotate}*PI/180," +
                        f"setpts={speed_video}",
                    "-af", self._format_atempo_chain(speed_audio),  # adjusts audio speed (chains if needed)
                    out_path
                ])

            except Exception as e:
                print(f"Ошибка при обработке видео {video}: {e}")
                continue  # продолжаем обработку следующих видео


    def generateConfig(self, index):
        
        config = f"""
        [configuration-set-video-options_{index}]
        # Frames per second
        fps={random.randint(50, 75)}
        # Color correction
        eq={random.uniform(-0.05, 0.05):.2f}
        # Rotate video
        rotate={random.uniform(-0.3, 0.3):.2f}
        # Zoom
        scale=iw:ih
        # Crop zoom
        crop=iw:ih
        # Delete metadata
        metadata=-1
        # Size hd720 hd1080
        width_height=hd1080
        # Set bitrate for video from 4000k to 6000k
        bit_m_video={random.randint(6000, 8000)}k
        # Set bitrate for sound
        bit_m_audio=192k
        # Cat image all around on the sides width
        crop_width={random.randint(0, 0)}
        # Cat image all around on the sides height
        crop_height={random.randint(0, 0)}
        # Fade out music
        fade=in:0:{random.randint(20, 60)}
        # Soft saturation adjustment
        vibrance={random.uniform(-0.1, 0.1):.2f}
        # Gamma effect weight
        gamma_weight={random.uniform(0.5, 1):.2f}
        # Red channel gamma
        gamma_r={random.uniform(0.9, 1.1):.2f}
        # Green channel gamma
        gamma_g={random.uniform(0.9, 1.1):.2f}
        # Blue channel gamma
        gamma_b={random.uniform(0.9, 1.1):.2f}
        # Overall gamma
        gamma={random.uniform(0.95, 1.05):.2f}
        # Adjust saturation
        saturation={random.uniform(1, 1.3):.2f}
        # Adjust contrast
        contrast={random.uniform(1, 1.2):.2f}
        # Normal speed for audio
        speed_audio=1.0
        # Normal speed for video
        speed_video=1.0*PTS
        # Format
        output=.mp4
        # Delete sources of videos
        delete_input=False
        # Use random values
        random_config=False
        # Mirror the video horizontally
        mirror_horizontally=hflip
        # Mirror the video vertically
        mirror_vertically=vflip
        # Gaussian blur
        gblur={random.uniform(0.1, 0.5):.2f}
        # Mix frames
        tmix_frames={random.uniform(1, 1.2):.2f}
        # Noise
        noise={random.uniform(1, 1.3):.2f}
        """
        return config


    def createConfing(self, count):
        
        output_file = self.configs_dir / "mass_videos_from_config.ini"
        with open(output_file, "w", encoding='utf-8') as file:
            for i in range(int(count)):
                config = self.generateConfig(i)
                file.write(config)

    
    def editVideoMassUniqFromOneVideo(self, count):
        self.createConfing(count)
        
        list_video = []

        config = configparser.ConfigParser()
        config.read(self.configs_dir / "mass_videos_from_config.ini", encoding="utf-8")
        
        # Use custom_video_path if provided, otherwise scan input_video_dir
        if hasattr(self, 'custom_video_path') and self.custom_video_path and self.custom_video_path.exists():
            # Use the custom video path directly
            print(f"✅ Using custom video path: {self.custom_video_path}")
            list_video.append(self.custom_video_path.name)
            input_video_path = self.custom_video_path
        else:
            # Fallback to scanning input_video_dir
            print(f"📁 Scanning input directory: {self.input_video_dir}")
            for _, _, files in os.walk(self.input_video_dir):
                for name in files:
                    print(name)
                    list_video.append(name)
            input_video_path = None  # Will be set per video in loop

        for i in range(0, int(count)):
            configSet = "configuration-set-video-options_" + str(i)
            print(configSet)
            for video in list_video:
                try:
                    # Logging the start of processing for a video
                    print(f"Начинаем обработку видео {video} с конфигурацией {configSet}")

                    # Получаем параметры из конфигурации
                    fps_raw = self._get_config_or_override(config, configSet, "fps")
                    metadata = self._get_config_or_override(config, configSet, "metadata")
                    scale = self._get_config_or_override(config, configSet, "scale")
                    crop = self._get_config_or_override(config, configSet, "crop")
                    width_height = self._get_config_or_override(config, configSet, "width_height")
                    bit_m_audio_raw = self._get_config_or_override(config, configSet, "bit_m_audio")
                    bit_m_video_raw = self._get_config_or_override(config, configSet, "bit_m_video")
                    crop_width_raw = self._get_config_or_override(config, configSet, "crop_width")
                    crop_height_raw = self._get_config_or_override(config, configSet, "crop_height")
                    fade = self._get_config_or_override(config, configSet, "fade")
                    vibrance_raw = self._get_config_or_override(config, configSet, "vibrance")
                    gamma_weight_raw = self._get_config_or_override(config, configSet, "gamma_weight")
                    gamma_r_raw = self._get_config_or_override(config, configSet, "gamma_r")
                    gamma_g_raw = self._get_config_or_override(config, configSet, "gamma_g")
                    gamma_b_raw = self._get_config_or_override(config, configSet, "gamma_b")
                    gamma_raw = self._get_config_or_override(config, configSet, "gamma")
                    saturation_raw = self._get_config_or_override(config, configSet, "saturation")
                    contrast_raw = self._get_config_or_override(config, configSet, "contrast")
                    eq_raw = self._get_config_or_override(config, configSet, "eq")
                    rotate_raw = self._get_config_or_override(config, configSet, "rotate")
                    speed_audio_raw = self._get_config_or_override(config, configSet, "speed_audio")
                    speed_video_raw = self._get_config_or_override(config, configSet, "speed_video")
                    output = self._get_config_or_override(config, configSet, "output")
                    delete_input = self._get_config_or_override(config, configSet, "delete_input")
                    random_config = self._get_config_or_override(config, configSet, "random_config")
                    mirror_horizontally = self._get_config_or_override(config, configSet, "mirror_horizontally")
                    mirror_vertically = self._get_config_or_override(config, configSet, "mirror_vertically")
                    gblur_raw = self._get_config_or_override(config, configSet, "gblur")
                    tmix_frames_raw = self._get_config_or_override(config, configSet, "tmix_frames")
                    noise_raw = self._get_config_or_override(config, configSet, "noise")

                    if random_config == "True":
                        print("Используется случайная конфигурация")

                    # Compute per-video values if JSON ranges are provided
                    total_count = int(count)
                    video_number = int(i + 1)
                    # Debug: Log video_number and key parameters for verification
                    print(f"\n{'='*70}")
                    print(f"📹 Processing video_number={video_number} of {total_count} (config section {configSet})")
                    print(f"{'='*70}")
                    
                    # Show what came from API overrides
                    if hasattr(self, 'overrides') and self.overrides:
                        print(f"   📥 API Overrides received:")
                        api_params = ["fps", "saturation", "contrast", "gamma", "bit_m_video", "bit_m_audio", 
                                     "gblur", "noise", "tmix_frames", "speed_video", "speed_audio"]
                        for param in api_params:
                            if param in self.overrides:
                                val = self.overrides[param]
                                print(f"      {param:20} = {val}")
                    
                    # Show raw values (from API or config)
                    print(f"   📋 Raw parameter values (from API/config):")
                    print(f"      fps_raw: {fps_raw} | saturation_raw: {saturation_raw} | contrast_raw: {contrast_raw}")
                    print(f"      bit_m_video_raw: {bit_m_video_raw} | bit_m_audio_raw: {bit_m_audio_raw}")
                    print(f"      gblur_raw: {gblur_raw} | noise_raw: {noise_raw} | tmix_frames_raw: {tmix_frames_raw}")
                    
                    bit_m_video = self._compute_param(bit_m_video_raw, total_count, video_number, default_unit="")
                    bit_m_audio = self._compute_param(bit_m_audio_raw, total_count, video_number, default_unit="")

                    # Compute for all numeric-like params
                    fps = self._compute_param(fps_raw, total_count, video_number)
                    crop_width = self._compute_param(crop_width_raw, total_count, video_number)
                    crop_height = self._compute_param(crop_height_raw, total_count, video_number)
                    vibrance = self._compute_param(vibrance_raw, total_count, video_number)
                    gamma_weight = self._compute_param(gamma_weight_raw, total_count, video_number)
                    gamma_r = self._compute_param(gamma_r_raw, total_count, video_number)
                    gamma_g = self._compute_param(gamma_g_raw, total_count, video_number)
                    gamma_b = self._compute_param(gamma_b_raw, total_count, video_number)
                    gamma = self._compute_param(gamma_raw, total_count, video_number)
                    saturation = self._compute_param(saturation_raw, total_count, video_number)
                    contrast = self._compute_param(contrast_raw, total_count, video_number)
                    eq = self._compute_param(eq_raw, total_count, video_number)
                    rotate = self._compute_param(rotate_raw, total_count, video_number)
                    gblur = self._compute_param(gblur_raw, total_count, video_number)
                    tmix_frames = self._compute_param(tmix_frames_raw, total_count, video_number)
                    tmix_frames = self._sanitize_tmix_frames(tmix_frames)
                    noise = self._compute_param(noise_raw, total_count, video_number)
                    speed_audio = self._compute_param(speed_audio_raw, total_count, video_number, round_default=False)
                    # Compute and format speed_video for setpts filter
                    computed_speed_video = self._compute_param(speed_video_raw, total_count, video_number, round_default=False)
                    speed_video = self._format_speed_video_for_setpts(computed_speed_video, speed_video_raw)
                    
                    # Debug: Show computed values for key parameters
                    print(f"   ✅ Computed values - fps: {fps}, saturation: {saturation}, contrast: {contrast}, gamma: {gamma}")
                    print(f"   ✅ Bitrates - video: {bit_m_video}, audio: {bit_m_audio}")
                    print(f"   ✅ Effects - gblur: {gblur}, noise: {noise}, tmix_frames: {tmix_frames}")
                    print(f"   ✅ Speed - video: {speed_video}, audio: {speed_audio}")
                    
                    # Compare expected (from API) vs actual (computed) values
                    print(f"\n   📋 PARAMETER COMPARISON (Expected from API vs Actual used):")
                    print(f"   {'='*70}")
                    
                    # Key parameters to compare
                    key_params = [
                        ("fps", fps_raw, fps),
                        ("saturation", saturation_raw, saturation),
                        ("contrast", contrast_raw, contrast),
                        ("gamma", gamma_raw, gamma),
                        ("gamma_r", gamma_r_raw, gamma_r),
                        ("gamma_g", gamma_g_raw, gamma_g),
                        ("gamma_b", gamma_b_raw, gamma_b),
                        ("bit_m_video", bit_m_video_raw, bit_m_video),
                        ("bit_m_audio", bit_m_audio_raw, bit_m_audio),
                        ("gblur", gblur_raw, gblur),
                        ("noise", noise_raw, noise),
                        ("tmix_frames", tmix_frames_raw, tmix_frames),
                        ("speed_video", speed_video_raw, speed_video),
                        ("speed_audio", speed_audio_raw, speed_audio),
                    ]
                    
                    for param_name, expected_raw, actual in key_params:
                        expected_str = str(expected_raw)
                        actual_str = str(actual)
                        match = "✅" if expected_str == actual_str or (isinstance(expected_raw, dict) and actual_str) else "⚠️"
                        print(f"   {match} {param_name:20} | Expected: {expected_str:25} | Actual: {actual_str}")
                    
                    print(f"   {'='*70}\n")

                    # Determine input video path
                    if hasattr(self, 'custom_video_path') and self.custom_video_path and self.custom_video_path.exists():
                        input_video_full_path = str(self.custom_video_path)
                        video_name_for_output = self.custom_video_path.stem
                    else:
                        input_video_full_path = str(self.input_video_dir / video)
                        video_name_for_output = Path(video).stem
                    
                    out_path = str(self.output_video_dir / f"{video_name_for_output}{str(i)}{output}")
                    report = {
                        "mode": "editVideoMassUniqFromOneVideo",
                        "input": input_video_full_path,
                        "output": out_path,
                        "config_section": configSet,
                        "parameters": {
                            "fps": fps,
                            "metadata": metadata,
                            "scale": scale,
                            "crop": crop,
                            "width_height": width_height,
                            "bit_m_audio": bit_m_audio,
                            "bit_m_video": bit_m_video,
                            "crop_width": crop_width,
                            "crop_height": crop_height,
                            "fade": fade,
                            "vibrance": vibrance,
                            "gamma_weight": gamma_weight,
                            "gamma_r": gamma_r,
                            "gamma_g": gamma_g,
                            "gamma_b": gamma_b,
                            "gamma": gamma,
                            "saturation": saturation,
                            "contrast": contrast,
                            "eq": eq,
                            "rotate": rotate,
                            "speed_audio": speed_audio,
                            "speed_video": speed_video,
                            "mirror_horizontally": mirror_horizontally,
                            "mirror_vertically": mirror_vertically,
                            "gblur": gblur,
                            "tmix_frames": tmix_frames,
                            "noise": noise,
                        }
                    }
                    self.reports.append(report)
                    try:
                        self.logger.info(json.dumps(report, ensure_ascii=False))
                    except Exception:
                        pass

                    # Parameters are already computed above (lines 675-699)
                    # No need to recompute - use the values already calculated
                    print(f"   ✅ Using computed params for ffmpeg: fps={fps}, bitrate_video={bit_m_video}, bitrate_audio={bit_m_audio}")
                    print(f"   ✅ Video filters: saturation={saturation}, contrast={contrast}, gamma={gamma}, gblur={gblur}, noise={noise}")

                    # Build ffmpeg command
                    ffmpeg_cmd = [
                        self.ffmpeg_path,  # ffmpeg programm which runs
                        "-i",  # input directory
                        input_video_full_path,
                        "-map_metadata", metadata,  # delete metadata
                        "-r", fps,  # Set FPS
                        "-b:v", bit_m_video,  # Set bitrate for video
                        "-b:a", bit_m_audio,  # Set bitrate for sound
                        "-vf", f"fade={fade},"  # Fade out of music
                            f"eq=brightness={eq},"  # Color correction
                            f"scale={scale},"  # Zoom
                            f"crop={crop},"  # Crop width and height
                            f"gblur=sigma={gblur},"  # Blur
                            f"tmix=frames={tmix_frames}:weights=1 1 1 1 1 1 1,"  # Motion blur effect
                            f"noise=alls={noise}:allf=t,"  # Noise
                            f"crop=in_w-{crop_width}:in_h-{crop_height},"  # Cut images on the sides
                            f"eq=gamma_weight={gamma_weight},"  # Gamma weight
                            f"eq=gamma_b={gamma_b},"
                            f"eq=gamma_g={gamma_g},"
                            f"eq=gamma_r={gamma_r},"
                            f"eq=gamma={gamma},"
                            f"eq=saturation={saturation},"
                            f"eq=contrast={contrast},"
                            f"rotate={rotate}*PI/180,"
                            f"setpts={speed_video}",  # Makes video faster/slower
                        "-af", self._format_atempo_chain(speed_audio),  # Adjust audio speed (chains if needed)
                        out_path  # Output path
                    ]
                    
                    # Log the ffmpeg command for debugging with final parameters
                    print(f"\n   🎬 FINAL FFMPEG PARAMETERS:")
                    print(f"   {'='*70}")
                    print(f"   Input:  {input_video_full_path}")
                    print(f"   Output: {out_path}")
                    print(f"   FPS: {fps} | Video bitrate: {bit_m_video} | Audio bitrate: {bit_m_audio}")
                    print(f"   Video filters chain:")
                    print(f"      - fade: {fade}")
                    print(f"      - eq brightness: {eq}")
                    print(f"      - scale: {scale} | crop: {crop}")
                    print(f"      - gblur sigma: {gblur}")
                    print(f"      - tmix frames: {tmix_frames}")
                    print(f"      - noise: {noise}")
                    print(f"      - crop: in_w-{crop_width}:in_h-{crop_height}")
                    print(f"      - gamma_weight: {gamma_weight} | gamma: {gamma}")
                    print(f"      - gamma_r: {gamma_r} | gamma_g: {gamma_g} | gamma_b: {gamma_b}")
                    print(f"      - saturation: {saturation} | contrast: {contrast}")
                    print(f"      - rotate: {rotate}*PI/180")
                    print(f"      - setpts: {speed_video}")
                    print(f"   Audio speed: {speed_audio}")
                    print(f"   {'='*70}\n")
                    
                    # Вызов subprocess с настройками для видео
                    subprocess.call(ffmpeg_cmd)

                    # Logging successful processing
                    print(f"Видео {input_video_full_path} успешно обработано и сохранено в {out_path}")

                    # Удаление исходных файлов (если необходимо)
                    if delete_input == "True":
                        # Only delete if it's from input_video_dir, not custom_video_path
                        if not (hasattr(self, 'custom_video_path') and self.custom_video_path and self.custom_video_path.exists()):
                            (self.input_video_dir / video).unlink(missing_ok=True)
                            print(f"Исходное видео {video} удалено")
                        else:
                            print(f"⚠️ Skipping deletion of custom video path: {input_video_full_path}")

                except Exception as e:
                    # Если ошибка произошла, выводим сообщение и продолжаем обработку следующих файлов
                    print(f"Ошибка при обработке видео {video}: {e}")
                    continue  # Переходим к следующему видео

    def get_reports(self):
        return list(self.reports)




script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent
configMode = configparser.ConfigParser()
configMode.read(project_root / "configs" / "config-mode.ini", encoding="utf-8")

mode = configMode.get("configuration-mode", "mode")
count = configMode.get("configuration-mode", "count")


if __name__ == "__main__":
    app = ImagesAndVideoMassUniq()
    app.start(mode, count)

