import tkinter as tk
from tkinter import filedialog, messagebox
import multiprocessing
import queue
import os
from datetime import datetime
import traceback
import torch

# 自作モジュールのインポート
import logging_manager
import gui_manager
import config_manager
import history_manager
import recording_manager
import process_manager

class AppCore:
    """
    アプリケーションのコアロジックを管理し、各マネージャーモジュールを連携させるクラス。
    """
    # M2M100の言語コード対応表
    LANGUAGE_LABELS = {
        "英語": "en", "日本語": "ja", "ベトナム語": "vi", "フランス語": "fr",
        "中国語": "zh", "スペイン語": "es", "ドイツ語": "de", "韓国語": "ko",
        "イタリア語": "it", "ロシア語": "ru", "ヒンディー語": "hi", "ポルトガル語": "pt",
        "トルコ語": "tr", "アラビア語": "ar", "タイ語": "th", "インドネシア語": "id",
        "オランダ語": "nl", "ポーランド語": "pl", "スウェーデン語": "sv", "ノルウェー語": "no"
    }
    LANGUAGES_DISPLAY = ["翻訳しない"] + ["自動検出"] + list(LANGUAGE_LABELS.keys())

    def __init__(self):
        self.root_window = tk.Tk()
        self.root_window.title("リアルタイム音声認識＆翻訳システム")
        self.root_window.geometry("1100x850")

        # 1. ログ管理の初期化
        self.log_queue = multiprocessing.Queue()
        self.logging_manager = logging_manager.LoggingManager(self.log_queue)
        self.app_log = self.logging_manager.app_log # ログ関数をショートカットとして保持

        self.app_log("アプリケーション初期化中...", "INFO")

        # 2. 設定とTkinter変数の初期化
        # config_manager.setup_tkinter_varsの戻り値を順番通りに受け取る
        (
            self.font_size_var, self.vad_var, self.min_volume_var, self.silent_limit_var,
            self.post_wait_var, self.model_size_var, self.noise_suppression_var, self.device_var,
            self.source_lang_var, self.lang1_var, self.lang2_var, self.lang3_var, self.lang4_var,
            self.sample_rate_var, self.frame_duration_var, self.min_audio_buffer_len_var,
            self.audio_device_id_var, self.m2m_model_name_var, self.max_text_lines_var,
            self.whisper_local_path_var, self.m2m_local_path_var,
            self.overlap_speech_mode_var, self.diarization_mode_var,
            self.pyannote_model_var, self.tts_enabled_var,
            self.audio_input_mode_var, self.audio_file_path_var,
            self.custom_vocabulary_var, self.exclude_words_var, self.daily_auto_save_enabled_var
        ) = config_manager.setup_tkinter_vars(self.root_window)

        self.setting_window = None # 設定ウィンドウの参照保持用

        # ConfigManagerの初期化
        self.config_manager = config_manager
        # 設定ファイルから値をロード
        self.load_settings()

        # 3. GUIマネージャーの初期化
        self.gui = gui_manager.GUIManager(
            self.root_window,
            self.font_size_var,
            self.source_lang_var,
            self.lang1_var,
            self.lang2_var,
            self.lang3_var,
            self.lang4_var,
            self.LANGUAGES_DISPLAY,
            self.open_settings,              # 設定ボタンのコールバック
            self.toggle_stream_processes,    # 開始/停止ボタンのコールバック
            self.save_main_text_to_file,     # テキスト保存ボタンのコールバック
            self.perform_history_search,     # 履歴検索のコールバック
            self.toggle_recording_session,   # 録音セッションボタンのコールバック
            self.app_log                     # ログ関数
        )

        # 4. ヒストリーマネージャーの初期化
        self.history_manager = history_manager.HistoryManager(
            self.gui,
            self.app_log,
            self.exclude_words_var,
            {
                'lang1': self.lang1_var,
                'lang2': self.lang2_var,
                'lang3': self.lang3_var,
                'lang4': self.lang4_var
            }
        )

        # 5. レコーディングマネージャーの初期化
        self.recording_manager = recording_manager.RecordingManager(
            self.gui,
            self.app_log,
            self.history_manager,
            self.daily_auto_save_enabled_var
        )
        
        # 6. プロセスマネージャーの初期化
        self.process_manager = process_manager.ProcessManager(self.app_log)
        
        self.streaming = False # ストリーム状態フラグ
        
        # プロセス間通信用キュー（起動時にProcessManagerから取得）
        self.text_q = None
        self.vad_status_queue = None
        self.audio_level_queue = None
        self.tts_queue = None

        # 終了イベントの紐付け
        self.root_window.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        self.app_log("アプリケーション起動完了。", "INFO")

        # 定期的なGUI更新ループを開始
        self.root_window.after(50, self.update_gui_from_queues)

    def run(self):
        """アプリケーションのメインループを開始"""
        self.root_window.mainloop()

    # --- コールバックメソッド ---

    def open_settings(self):
        """設定ウィンドウを開く"""
        # GUIManagerのopen_settings_windowメソッドを呼び出す
        self.setting_window = self.gui.open_settings_window(
            self.setting_window,
            self.app_log,
            self.font_size_var, self.vad_var, self.min_volume_var, self.silent_limit_var,
            self.post_wait_var, self.model_size_var, self.noise_suppression_var, self.device_var,
            self.source_lang_var, self.lang1_var, self.lang2_var, self.lang3_var, self.lang4_var,
            self.sample_rate_var, self.frame_duration_var, self.min_audio_buffer_len_var,
            self.audio_device_id_var, self.m2m_model_name_var, self.max_text_lines_var,
            self.whisper_local_path_var, self.m2m_local_path_var,
            self.overlap_speech_mode_var, self.diarization_mode_var,
            self.pyannote_model_var, self.tts_enabled_var,
            self.audio_input_mode_var, self.audio_file_path_var,
            self.custom_vocabulary_var, self.exclude_words_var, self.daily_auto_save_enabled_var,
            self.LANGUAGES_DISPLAY,
            self.save_settings # 保存ボタンが押された時のコールバック
        )

    def save_settings(self):
        """現在の設定をファイルに保存"""
        self.config_manager.save_settings(
            self.app_log,
            self.font_size_var, self.vad_var, self.min_volume_var, self.silent_limit_var,
            self.post_wait_var, self.model_size_var, self.noise_suppression_var, self.device_var,
            self.source_lang_var, self.lang1_var, self.lang2_var, self.lang3_var, self.lang4_var,
            self.sample_rate_var, self.frame_duration_var, self.min_audio_buffer_len_var,
            self.audio_device_id_var, self.m2m_model_name_var, self.max_text_lines_var,
            self.whisper_local_path_var, self.m2m_local_path_var,
            self.overlap_speech_mode_var, self.diarization_mode_var,
            self.pyannote_model_var, self.tts_enabled_var,
            self.audio_input_mode_var, self.audio_file_path_var,
            self.custom_vocabulary_var, self.exclude_words_var, self.daily_auto_save_enabled_var
        )

    def load_settings(self):
        """設定ファイルから値を読み込む"""
        self.config_manager.load_settings(
            self.app_log,
            self.LANGUAGES_DISPLAY,
            self.font_size_var, self.vad_var, self.min_volume_var, self.silent_limit_var,
            self.post_wait_var, self.model_size_var, self.noise_suppression_var, self.device_var,
            self.source_lang_var, self.lang1_var, self.lang2_var, self.lang3_var, self.lang4_var,
            self.sample_rate_var, self.frame_duration_var, self.min_audio_buffer_len_var,
            self.audio_device_id_var, self.m2m_model_name_var, self.max_text_lines_var,
            self.whisper_local_path_var, self.m2m_local_path_var,
            self.overlap_speech_mode_var, self.diarization_mode_var,
            self.pyannote_model_var, self.tts_enabled_var,
            self.audio_input_mode_var, self.audio_file_path_var,
            self.custom_vocabulary_var, self.exclude_words_var, self.daily_auto_save_enabled_var
        )

    def save_main_text_to_file(self):
        """メインテキストエリアの内容をテキストファイルとして保存"""
        try:
            text_content = self.gui.get_main_text_widget().get("1.0", tk.END).strip()
            if not text_content:
                self.gui.show_info_message("情報", "保存するテキストがありません。")
                return

            initial_file = f"transcript_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            file_path = filedialog.asksaveasfilename(
                defaultextension=".txt",
                initialfile=initial_file,
                filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
                title="テキストを保存"
            )
            
            if file_path:
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(text_content)
                self.app_log(f"テキストを保存しました: {file_path}", "INFO")
                self.gui.show_info_message("完了", "テキストを保存しました。")
        except Exception as e:
            self.app_log(f"テキスト保存エラー: {e}", "ERROR")
            self.gui.show_error_message("エラー", f"保存中にエラーが発生しました: {e}")

    def perform_history_search(self):
        """履歴検索を実行（HistoryManagerに委譲）"""
        self.history_manager.perform_history_search()

    def toggle_recording_session(self):
        """録音セッションの開始/停止（RecordingManagerに委譲）"""
        self.recording_manager.toggle_session() # 注: RecordingManager側のメソッド名はtoggle_recording_sessionの場合、それに合わせる
        # user file check: recording_manager.py has 'toggle_recording_session'
        self.recording_manager.toggle_recording_session()

    def toggle_stream_processes(self):
        """音声認識プロセスの開始/停止切り替え"""
        if not self.streaming:
            # --- 開始処理 ---
            self.app_log("音声認識を開始します...", "INFO")
            current_config = self.get_config_dict()
            
            # ファイル入力モードの場合のチェック
            if current_config['audio_input_mode'] == "ファイル":
                if not current_config['audio_file_path'] or not os.path.exists(current_config['audio_file_path']):
                    self.gui.show_error_message("エラー", "音声ファイルが見つかりません。パスを確認してください。")
                    return

            try:
                # プロセスマネージャーでプロセス群を起動
                queues, _ = self.process_manager.start_processes(current_config)
                
                # 取得したキューをインスタンス変数に保持
                self.text_q = queues["text_q"]
                self.vad_status_queue = queues["vad_status_queue"]
                self.audio_level_queue = queues["audio_level_queue"]
                self.tts_queue = queues["tts_queue"]
                
                self.streaming = True
                self.gui.set_start_button_text("音声入力停止")
                
                # 録音マネージャーの状態更新（自動保存モードの場合の制御など）
                self.recording_manager.update_gui_elements_for_recording_state()
                self.recording_manager.initialize_daily_log_file() # 自動保存ファイルの準備

            except Exception as e:
                self.app_log(f"プロセス開始エラー: {e}\n{traceback.format_exc()}", "ERROR")
                self.gui.show_error_message("エラー", f"プロセスを開始できませんでした:\n{e}")
                self.streaming = False
                self.gui.set_start_button_text("音声入力開始")

        else:
            # --- 停止処理 ---
            self.app_log("音声認識を停止します...", "INFO")
            self.process_manager.stop_processes()
            self.streaming = False
            self.gui.set_start_button_text("音声入力開始")
            self.gui.update_audio_activity_indicator(False)
            self.gui.update_vu_meter(0.0)
            
            # 録音ボタンの状態をリセット
            self.gui.set_recording_session_button_state("normal")

    def update_gui_from_queues(self):
        """
        キューを監視し、GUIと各マネージャーを更新するメインループ。
        Tkinterのメインスレッドで実行される。
        """
        # 1. ログキューの処理
        while not self.log_queue.empty():
            try:
                log_data = self.log_queue.get_nowait()
                self.gui.update_log_display(log_data)
            except queue.Empty:
                break

        # 2. テキスト結果キューの処理（文字起こし・翻訳結果）
        if self.text_q:
            while not self.text_q.empty():
                try:
                    data = self.text_q.get_nowait()
                    
                    if "error" in data:
                        self.app_log(data["error"], "ERROR")
                        continue

                    # タイムスタンプの補完（モデル側で付与されていない場合）
                    if "timestamp" not in data or not data["timestamp"]:
                        data["timestamp"] = datetime.now().strftime("%H:%M:%S")

                    # GUIへの表示用テキスト作成
                    source_text = data.get("source_text", "")
                    translations = data.get("translations", {})
                    speaker_id = data.get("speaker_id", "不明")
                    
                    display_text = f"[{data['timestamp']}] "
                    if speaker_id != "不明":
                         display_text += f"話者{speaker_id}: "
                    display_text += f"{source_text}\n"
                    
                    for lang, trans_text in translations.items():
                        if trans_text:
                            display_text += f"  - {lang}: {trans_text}\n"
                    display_text += "\n"
                    
                    # 各マネージャーへのデータ配布
                    self.gui.append_to_main_text_widget(display_text)
                    self.history_manager.add_history_entry(data)
                    self.recording_manager.add_transcript_to_session(data)
                    
                    # TTS処理（有効な場合）
                    if self.tts_queue and self.tts_enabled_var.get():
                        # ここでは例として「翻訳先1」または「元言語」を読み上げる
                        # 必要に応じて設定で読み上げ言語を選べるように拡張可能
                        text_to_speak = translations.get(self.lang1_var.get(), "")
                        if not text_to_speak:
                            text_to_speak = source_text
                        if text_to_speak:
                            self.tts_queue.put(text_to_speak)

                except queue.Empty:
                    break

        # 3. VADステータスの処理（インジケーター）
        if self.vad_status_queue:
            try:
                is_speech = False
                # キューに溜まっている最新の状態のみを取得
                while not self.vad_status_queue.empty():
                    is_speech = self.vad_status_queue.get_nowait()
                self.gui.update_audio_activity_indicator(is_speech)
            except queue.Empty:
                pass

        # 4. オーディオレベルの処理（VUメーター）
        if self.audio_level_queue:
            try:
                level = 0.0
                while not self.audio_level_queue.empty():
                    level = self.audio_level_queue.get_nowait()
                self.gui.update_vu_meter(level)
            except queue.Empty:
                pass

        # ループ継続（50ミリ秒後）
        self.root_window.after(50, self.update_gui_from_queues)

    def on_closing(self):
        """アプリケーション終了時の処理"""
        if messagebox.askokcancel("終了", "アプリケーションを終了しますか？"):
            self.app_log("終了処理を実行中...", "INFO")
            self.recording_manager.handle_app_closing() # 録音ファイルのクローズ等
            self.process_manager.stop_processes()       # バックグラウンドプロセスの停止
            self.root_window.destroy()

    def get_config_dict(self):
        """現在のTkinter変数の値から設定辞書を作成して返す"""
        config = {
            'font_size': self.font_size_var.get(),
            'vad_mode': self.vad_var.get(),
            'min_volume': self.min_volume_var.get(),
            'silent_limit': self.silent_limit_var.get(),
            'post_wait': self.post_wait_var.get(),
            'model_size': self.model_size_var.get(),
            'noise_suppression': self.noise_suppression_var.get(),
            'device': self.device_var.get(),
            'source_lang': self.source_lang_var.get(),
            # 言語コードの取得ロジック（config_manager.pyの_get_lang_code相当が必要だが、
            # 現状のProcessManager/ModelProcessorはGUI表示名をそのまま渡してconfig内でコード変換、
            # あるいはModelProcessor内で変換しているか確認。
            # model_processor.pyを見ると `config['lang1_code']` を参照している。
            # ここで変換が必要。
            'lang1': self.lang1_var.get(),
            'lang2': self.lang2_var.get(),
            'lang3': self.lang3_var.get(),
            'lang4': self.lang4_var.get(),
            'sample_rate': self.sample_rate_var.get(),
            'frame_duration': self.frame_duration_var.get(),
            'min_audio_buffer_len': self.min_audio_buffer_len_var.get(),
            'audio_device_id': self.audio_device_id_var.get(),
            'm2m_model_name': self.m2m_model_name_var.get(),
            'max_text_lines': self.max_text_lines_var.get(),
            'whisper_local_path': self.whisper_local_path_var.get(),
            'm2m_local_path': self.m2m_local_path_var.get(),
            'overlap_speech_mode_enabled': self.overlap_speech_mode_var.get(),
            'diarization_mode': self.diarization_mode_var.get(),
            'pyannote_model': self.pyannote_model_var.get(),
            'tts_enabled': self.tts_enabled_var.get(),
            'audio_input_mode': self.audio_input_mode_var.get(),
            'audio_file_path': self.audio_file_path_var.get(),
            'custom_vocabulary': self.custom_vocabulary_var.get(),
            'exclude_words': self.exclude_words_var.get(),
            'daily_auto_save_enabled': self.daily_auto_save_enabled_var.get()
        }

        # 言語コードの補完
        config['source_lang_code'] = self.LANGUAGE_LABELS.get(config['source_lang'], "ja") # デフォルト日本語
        config['lang1_code'] = self.LANGUAGE_LABELS.get(config['lang1'], None)
        config['lang2_code'] = self.LANGUAGE_LABELS.get(config['lang2'], None)
        config['lang3_code'] = self.LANGUAGE_LABELS.get(config['lang3'], None)
        config['lang4_code'] = self.LANGUAGE_LABELS.get(config['lang4'], None)
        
        # モデルプロセッサ側で使う actual_device は process_manager で決定されるが、
        # 自動判定のヒントとして渡す
        config['actual_device'] = config['device'] if config['device'] != "自動" else "cpu"

        return config