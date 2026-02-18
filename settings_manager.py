import tkinter as tk
import json
import os

# global_vars モジュール全体をインポート
import global_vars

# 設定ファイル名
SETTINGS_FILE = 'settings.json'

def setup_tkinter_vars():
    """
    Tkinterの変数を初期化し、global_varsに割り当てる。
    この関数はTkinterのルートウィンドウが作成された後に呼び出す必要がある。
    """
    global_vars.font_size_var = tk.IntVar(value=14) # デフォルト値を設定
    global_vars.vad_var = tk.IntVar(value=3)
    global_vars.min_volume_var = tk.IntVar(value=500)
    global_vars.silent_limit_var = tk.IntVar(value=20)
    global_vars.post_wait_var = tk.DoubleVar(value=0.5)
    global_vars.model_size_var = tk.StringVar(value="small")
    global_vars.noise_suppression_var = tk.BooleanVar(value=True)
    global_vars.device_var = tk.StringVar(value="自動")
    global_vars.source_lang_var = tk.StringVar(value="日本語")
    global_vars.lang1_var = tk.StringVar(value="英語")
    global_vars.lang2_var = tk.StringVar(value="翻訳しない")
    global_vars.lang3_var = tk.StringVar(value="翻訳しない")
    global_vars.lang4_var = tk.StringVar(value="翻訳しない")
    global_vars.sample_rate_var = tk.IntVar(value=16000)
    global_vars.frame_duration_var = tk.IntVar(value=30)
    global_vars.min_audio_buffer_len_var = tk.DoubleVar(value=1.5)
    global_vars.audio_device_id_var = tk.StringVar(value="デフォルト")
    global_vars.m2m_model_name_var = tk.StringVar(value="facebook/m2m100_418M")
    global_vars.max_text_lines_var = tk.IntVar(value=100)

def load_settings():
    """設定ファイルをロードし、Tkinter変数に設定を適用する。"""
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                settings = json.load(f)
                
                # Tkinter変数が初期化されていることを前提に、設定を適用
                # 変数ごとに存在チェックと値の適用を行う
                # .get() の第2引数（デフォルト値）は、ファイルに存在しない場合の変数の現在の値になるように修正
                if global_vars.font_size_var:
                    global_vars.font_size_var.set(settings.get('font_size', global_vars.font_size_var.get()))
                if global_vars.vad_var:
                    global_vars.vad_var.set(settings.get('vad_mode', global_vars.vad_var.get()))
                if global_vars.min_volume_var:
                    global_vars.min_volume_var.set(settings.get('min_volume', global_vars.min_volume_var.get()))
                if global_vars.silent_limit_var:
                    global_vars.silent_limit_var.set(settings.get('silent_limit', global_vars.silent_limit_var.get()))
                if global_vars.post_wait_var:
                    global_vars.post_wait_var.set(settings.get('post_wait', global_vars.post_wait_var.get()))
                if global_vars.model_size_var:
                    global_vars.model_size_var.set(settings.get('model_size', global_vars.model_size_var.get()))
                if global_vars.noise_suppression_var:
                    global_vars.noise_suppression_var.set(settings.get('noise_suppression', global_vars.noise_suppression_var.get()))
                if global_vars.device_var:
                    global_vars.device_var.set(settings.get('device', global_vars.device_var.get()))
                if global_vars.source_lang_var:
                    global_vars.source_lang_var.set(settings.get('source_lang', global_vars.source_lang_var.get()))
                if global_vars.lang1_var:
                    global_vars.lang1_var.set(settings.get('lang1', global_vars.lang1_var.get()))
                if global_vars.lang2_var:
                    global_vars.lang2_var.set(settings.get('lang2', global_vars.lang2_var.get()))
                if global_vars.lang3_var:
                    global_vars.lang3_var.set(settings.get('lang3', global_vars.lang3_var.get()))
                if global_vars.lang4_var:
                    global_vars.lang4_var.set(settings.get('lang4', global_vars.lang4_var.get()))
                if global_vars.sample_rate_var:
                    global_vars.sample_rate_var.set(settings.get('sample_rate', global_vars.sample_rate_var.get()))
                if global_vars.frame_duration_var:
                    global_vars.frame_duration_var.set(settings.get('frame_duration', global_vars.frame_duration_var.get()))
                if global_vars.min_audio_buffer_len_var:
                    global_vars.min_audio_buffer_len_var.set(settings.get('min_audio_buffer_len', global_vars.min_audio_buffer_len_var.get()))
                if global_vars.audio_device_id_var:
                    global_vars.audio_device_id_var.set(settings.get('audio_device_id', global_vars.audio_device_id_var.get()))
                if global_vars.m2m_model_name_var:
                    global_vars.m2m_model_name_var.set(settings.get('m2m_model_name', global_vars.m2m_model_name_var.get()))
                if global_vars.max_text_lines_var:
                    global_vars.max_text_lines_var.set(settings.get('max_text_lines', global_vars.max_text_lines_var.get()))

            global_vars.app_log("設定をロードしました。", "INFO")
    except Exception as e:
        global_vars.app_log(f"設定のロード中にエラーが発生しました: {e}", "ERROR")

def save_settings():
    """現在のTkinter変数の設定をファイルに保存する。"""
    settings = {
        'font_size': global_vars.font_size_var.get(),
        'vad_mode': global_vars.vad_var.get(),
        'min_volume': global_vars.min_volume_var.get(),
        'silent_limit': global_vars.silent_limit_var.get(),
        'post_wait': global_vars.post_wait_var.get(),
        'model_size': global_vars.model_size_var.get(),
        'noise_suppression': global_vars.noise_suppression_var.get(),
        'device': global_vars.device_var.get(),
        'source_lang': global_vars.source_lang_var.get(),
        'lang1': global_vars.lang1_var.get(),
        'lang2': global_vars.lang2_var.get(),
        'lang3': global_vars.lang3_var.get(),
        'lang4': global_vars.lang4_var.get(),
        'sample_rate': global_vars.sample_rate_var.get(),
        'frame_duration': global_vars.frame_duration_var.get(),
        'min_audio_buffer_len': global_vars.min_audio_buffer_len_var.get(),
        'audio_device_id': global_vars.audio_device_id_var.get(),
        'm2m_model_name': global_vars.m2m_model_name_var.get(),
        'max_text_lines': global_vars.max_text_lines_var.get()
    }
    try:
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(settings, f, indent=4)
        global_vars.app_log("設定を保存しました。", "INFO")
    except Exception as e:
        global_vars.app_log(f"設定の保存中にエラーが発生しました: {e}", "ERROR")