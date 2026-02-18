import tkinter as tk
import json
import os

SETTINGS_FILE = 'settings.json'

# 【ASRモデル選択肢のリストを新設・拡張】
# このリストが設定画面のドロップダウンに表示されます。
ASR_MODEL_OPTIONS = [
    # --- Faster Whisper モデル (高速性重視) ---
    "Whisper large-v3 (高速化)",    
    "Whisper large-v2 (高速化)",
    "Whisper medium (高速化)",
    "Whisper small (高速化)",
    
    # --- Hugging Face 高精度・日本語特化モデル (精度重視) ---
    "rinna/nue-asr (高精度・日本語)",
    "reazon-ai/reazonspeech-v2.0 (高精度・日本語)",
    
    # --- Hugging Face マルチモーダル・高精度モデル (導入が複雑なため注意) ---
    "facebook/seamless-m4t-large (マルチモーダル)"
]

def setup_tkinter_vars(root_window):
    """
    Tkinterの変数を初期化し、ルートウィンドウに紐づける。
    初期化された変数群をタプルで返す。
    """
    font_size_var = tk.IntVar(master=root_window, value=18)
    vad_var = tk.IntVar(master=root_window, value=3)
    min_volume_var = tk.IntVar(master=root_window, value=500)
    silent_limit_var = tk.IntVar(master=root_window, value=10)
    post_wait_var = tk.DoubleVar(master=root_window, value=0.5)
    # 【修正】モデル選択のデフォルト値を新しいリストの先頭に
    model_size_var = tk.StringVar(master=root_window, value=ASR_MODEL_OPTIONS[0]) 
    noise_suppression_var = tk.BooleanVar(master=root_window, value=True)
    device_var = tk.StringVar(master=root_window, value="自動") 

    source_lang_var = tk.StringVar(master=root_window, value="日本語")
    lang1_var = tk.StringVar(master=root_window, value="英語")
    lang2_var = tk.StringVar(master=root_window, value="翻訳しない")
    lang3_var = tk.StringVar(master=root_window, value="翻訳しない")
    lang4_var = tk.StringVar(master=root_window, value="翻訳しない")
    
    sample_rate_var = tk.IntVar(master=root_window, value=16000)
    # 修正: frame_durationのデフォルトを10msに設定し、webrtcvadがサポートする値に限定
    frame_duration_var = tk.IntVar(master=root_window, value=10) 
    min_audio_buffer_len_var = tk.DoubleVar(master=root_window, value=1.0)
    audio_device_id_var = tk.StringVar(master=root_window, value="デフォルト")
    m2m_model_name_var = tk.StringVar(master=root_window, value="facebook/m2m100_1.2B")
    max_text_lines_var = tk.IntVar(master=root_window, value=100)

    whisper_local_path_var = tk.StringVar(master=root_window, value="")
    m2m_local_path_var = tk.StringVar(master=root_window, value="")
    
    # 後続の変数群
    overlap_speech_mode_var = tk.BooleanVar(master=root_window, value=False)
    diarization_mode_var = tk.StringVar(master=root_window, value="無効")
    pyannote_model_var = tk.StringVar(master=root_window, value="pyannote/speaker-diarization-3.1")
    tts_enabled_var = tk.BooleanVar(master=root_window, value=False) 
    audio_input_mode_var = tk.StringVar(master=root_window, value="マイク")
    audio_file_path_var = tk.StringVar(master=root_window, value="")
    custom_vocabulary_var = tk.StringVar(master=root_window, value="")
    exclude_words_var = tk.StringVar(master=root_window, value="")
    daily_auto_save_enabled_var = tk.BooleanVar(master=root_window, value=False)
    
    # すべての変数をタプルで返す
    return (font_size_var, vad_var, min_volume_var, silent_limit_var, 
            post_wait_var, model_size_var, noise_suppression_var, device_var, 
            source_lang_var, lang1_var, lang2_var, lang3_var, lang4_var, 
            sample_rate_var, frame_duration_var, min_audio_buffer_len_var, 
            audio_device_id_var, m2m_model_name_var, max_text_lines_var, 
            whisper_local_path_var, m2m_local_path_var, 
            overlap_speech_mode_var, diarization_mode_var, 
            pyannote_model_var, tts_enabled_var, 
            audio_input_mode_var, audio_file_path_var, 
            custom_vocabulary_var, exclude_words_var, daily_auto_save_enabled_var)

def get_lang_value_local(lang_var):
    """lang_varの値を返すヘルパー関数。"""
    return lang_var.get()

def load_settings(app_log_func, languages_display, *tkinter_vars):
    """設定ファイルから設定を読み込み、Tkinter変数に適用する。"""
    if not os.path.exists(SETTINGS_FILE):
        app_log_func(f"設定ファイル '{SETTINGS_FILE}' が見つかりません。デフォルト値を使用します。", "WARNING")
        return
        
    try:
        with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
            settings = json.load(f)

        # 辞書のキーとtkinter_varsのインデックスのマッピング
        var_keys = [
            'font_size', 'vad_mode', 'min_volume', 'silent_limit', 'post_wait', 
            'model_size', 'noise_suppression', 'device', 'source_lang', 'lang1', 
            'lang2', 'lang3', 'lang4', 'sample_rate', 'frame_duration', 
            'min_audio_buffer_len', 'audio_device_id', 'm2m_model_name', 
            'max_text_lines', 'whisper_local_path', 'm2m_local_path', 
            'overlap_speech_mode_enabled', 'diarization_mode', 'pyannote_model',
            'tts_enabled', 'audio_input_mode', 'audio_file_path', 'custom_vocabulary',
            'exclude_words', 'daily_auto_save_enabled'
        ]

        for i, key in enumerate(var_keys):
            if key in settings:
                value = settings[key]
                
                # model_size設定は ASR_MODEL_OPTIONS に存在するかチェック
                if key == 'model_size':
                    if value not in ASR_MODEL_OPTIONS:
                        value = ASR_MODEL_OPTIONS[0] # 無効な値はデフォルトにリセット

                # 言語設定は LANGUAGES_DISPLAY に存在するかチェック
                if key.startswith('lang') and key != 'lang4':
                    if value not in languages_display:
                        value = "翻訳しない" # 無効な値はリセット

                # Tkinter変数に設定を適用
                var = tkinter_vars[i]
                if isinstance(var, tk.IntVar) or isinstance(var, tk.BooleanVar):
                    var.set(int(value))
                elif isinstance(var, tk.DoubleVar):
                    var.set(float(value))
                elif isinstance(var, tk.StringVar):
                    var.set(value)

        app_log_func("設定をロードしました。", "INFO")

    except Exception as e:
        app_log_func(f"設定のロード中にエラーが発生しました: {e}", "ERROR")

def save_settings(app_log_func, *tkinter_vars):
    """現在のTkinter変数の設定をファイルに保存する。"""
    settings = {
        'font_size': tkinter_vars[0].get(),
        'vad_mode': tkinter_vars[1].get(),
        'min_volume': tkinter_vars[2].get(),
        'silent_limit': tkinter_vars[3].get(),
        'post_wait': tkinter_vars[4].get(),
        'model_size': tkinter_vars[5].get(),
        'noise_suppression': tkinter_vars[6].get(),
        'device': tkinter_vars[7].get(),
        'source_lang': tkinter_vars[8].get(),
        'lang1': get_lang_value_local(tkinter_vars[9]),
        'lang2': get_lang_value_local(tkinter_vars[10]),
        'lang3': get_lang_value_local(tkinter_vars[11]),
        'lang4': get_lang_value_local(tkinter_vars[12]),
        'sample_rate': tkinter_vars[13].get(),
        'frame_duration': tkinter_vars[14].get(),
        'min_audio_buffer_len': tkinter_vars[15].get(),
        'audio_device_id': tkinter_vars[16].get(),
        'm2m_model_name': tkinter_vars[17].get(),
        'max_text_lines': tkinter_vars[18].get(),
        'whisper_local_path': tkinter_vars[19].get(),
        'm2m_local_path': tkinter_vars[20].get(),
        'overlap_speech_mode_enabled': tkinter_vars[21].get(),
        'diarization_mode': tkinter_vars[22].get(),
        'pyannote_model': tkinter_vars[23].get(),
        'tts_enabled': tkinter_vars[24].get(),
        'audio_input_mode': tkinter_vars[25].get(),
        'audio_file_path': tkinter_vars[26].get(),
        'custom_vocabulary': tkinter_vars[27].get(),
        'exclude_words': tkinter_vars[28].get(),
        'daily_auto_save_enabled': tkinter_vars[29].get(),
    }
    
    try:
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(settings, f, indent=4)
        app_log_func("設定を保存しました。", "INFO")
    except Exception as e:
        app_log_func(f"設定の保存中にエラーが発生しました: {e}", "ERROR")