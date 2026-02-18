import os
from datetime import datetime, date
import traceback

class RecordingManager:
    """
    手動録音セッションと日次自動保存のロジックを管理するクラス。
    """
    def __init__(self, gui_manager, app_log_func, history_manager, daily_auto_save_enabled_var):
        """
        RecordingManagerのコンストラクタ。
        Args:
            gui_manager (GUIManager): GUI操作のためのGUIManagerインスタンス。
            app_log_func (function): ログ出力用の関数。
            history_manager (HistoryManager): 履歴操作のためのHistoryManagerインスタンス。
            daily_auto_save_enabled_var (tk.BooleanVar): 日次自動保存の有効/無効を管理するTkinter変数。
        """
        self.gui = gui_manager
        self.app_log = app_log_func
        self.history_manager = history_manager
        self.daily_auto_save_enabled_var = daily_auto_save_enabled_var

        # 手動録音セッション関連の変数
        self.is_recording_session_active = False
        self.current_session_start_time = None
        self.current_session_name = ""
        self.current_session_transcript_data = [] # 現在のセッションの文字起こしデータを保持

        # 日次自動保存関連の変数
        self.current_daily_file_path = None
        self.current_daily_file_handle = None
        self.last_checked_date = None # 最後に日付をチェックした日

    def toggle_recording_session(self):
        """録音セッションの開始/停止を切り替える。"""
        if self.daily_auto_save_enabled_var.get():
            self.gui.show_info_message("情報", "日次自動保存が有効なため、手動録音セッションは無効です。")
            self.app_log("日次自動保存が有効なため、手動録音セッションの開始をブロックしました。", "INFO")
            return

        if not self.is_recording_session_active:
            # 録音開始
            session_name = self.gui.ask_string_dialog("録音セッション名", "録音セッションの名前を入力してください:")
            if session_name is None: # キャンセルされた場合
                self.app_log("録音セッションの開始がキャンセルされました。", "INFO")
                return

            if not session_name.strip():
                session_name = datetime.now().strftime("%Y%m%d_%H%M%S") + "_無題のセッション"
                self.gui.show_info_message("情報", f"セッション名が入力されなかったため、自動的に「{session_name}」と設定されました。")

            self.is_recording_session_active = True
            self.current_session_start_time = datetime.now()
            self.current_session_name = session_name.strip()
            self.current_session_transcript_data = [] # 新しいセッションのためにデータをクリア

            self.gui.set_recording_session_button_state("normal") # ボタンの有効化
            self.gui.get_recording_session_button().config(text="録音セッション停止")
            self.gui.update_recording_indicator(True) # 赤色に点灯
            self.app_log(f"録音セッション「{self.current_session_name}」を開始しました。", "INFO")
            self.gui.show_info_message("録音開始", f"録音セッション「{self.current_session_name}」を開始しました。")

        else:
            # 録音停止
            self.is_recording_session_active = False
            self.gui.get_recording_session_button().config(text="録音セッション開始")
            self.gui.update_recording_indicator(False) # 灰色に戻す
            self.app_log(f"録音セッション「{self.current_session_name}」を停止しました。", "INFO")
            self.gui.show_info_message("録音停止", f"録音セッション「{self.current_session_name}」を停止しました。")
            
            self._save_current_session_transcript() # 録音内容をファイルに保存

            # セッション情報をリセット
            self.current_session_start_time = None
            self.current_session_name = ""
            self.current_session_transcript_data = []

    def add_transcript_to_session(self, output_data):
        """
        文字起こし結果を現在の録音セッションまたは日次ログに追加する。
        Args:
            output_data (dict): 文字起こしと翻訳のデータ。
        """
        # 手動録音セッションがアクティブな場合
        if self.is_recording_session_active:
            self.current_session_transcript_data.append(output_data.copy()) # コピーを追加

        # 日次自動保存が有効な場合
        if self.daily_auto_save_enabled_var.get() and self.current_daily_file_handle:
            timestamp_str = output_data["timestamp"]
            source_text_daily = output_data["source_text"] # 日次ログにはフィルター適用前のオリジナルを保存
            translations_daily = output_data["translations"]

            try:
                if output_data.get("speaker_id"):
                    self.current_daily_file_handle.write(f"[{timestamp_str}] 話者{output_data['speaker_id']}: {source_text_daily}\n")
                else:
                    self.current_daily_file_handle.write(f"[{timestamp_str}] {source_text_daily}\n")
                
                for lang_key, translated_text in translations_daily.items():
                    self.current_daily_file_handle.write(f"  → {lang_key}: {translated_text}\n")
                self.current_daily_file_handle.write("\n")
                self.current_daily_file_handle.flush() # 即座にディスクに書き込む
            except Exception as e:
                self.app_log(f"日次ログへの書き込み中にエラーが発生しました: {e}\n{traceback.format_exc()}", "ERROR")


    def _save_current_session_transcript(self):
        """現在の録音セッションの文字起こし内容をファイルに保存し、履歴に追加する。"""
        if not self.current_session_transcript_data:
            self.app_log("保存する録音セッションのデータがありません。", "WARNING")
            return

        output_dir = "transcripts"
        os.makedirs(output_dir, exist_ok=True)

        timestamp_str = self.current_session_start_time.strftime("%Y%m%d_%H%M%S")
        safe_session_name = "".join(c for c in self.current_session_name if c.isalnum() or c in (' ', '_')).strip()
        if not safe_session_name:
            safe_session_name = "untitled_session"
        file_name = f"{timestamp_str}_{safe_session_name}.txt"
        file_path = os.path.join(output_dir, file_name)

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(f"--- 録音セッション開始: {self.current_session_name} ({self.current_session_start_time.strftime('%Y-%m-%d %H:%M:%S')}) ---\n\n")
                for entry in self.current_session_transcript_data:
                    timestamp = entry["timestamp"]
                    source_text = entry["source_text"]
                    translations = entry["translations"]
                    speaker_id = entry.get("speaker_id", None)

                    if speaker_id:
                        f.write(f"[{timestamp}] 話者{speaker_id}: {source_text}\n")
                    else:
                        f.write(f"[{timestamp}] {source_text}\n")
                    
                    for lang_key, translated_text in translations.items():
                        f.write(f"  → {lang_key}: {translated_text}\n")
                    f.write("\n")
                
                end_time = datetime.now()
                f.write(f"--- 録音セッション終了: ({end_time.strftime('%Y-%m-%d %H:%M:%S')}) ---\n")

            self.app_log(f"録音セッション「{self.current_session_name}」の内容を '{file_path}' に保存しました。", "INFO")

            # 履歴にセッションサマリーを追加
            session_summary_entry = {
                "timestamp": datetime.now().strftime("%H:%M:%S"),
                "type": "session_summary",
                "session_name": self.current_session_name,
                "start_time": self.current_session_start_time.strftime("%H:%M:%S"),
                "end_time": end_time.strftime("%H:%M:%S"),
                "file_path": file_path
            }
            self.history_manager.add_history_entry(session_summary_entry)

        except Exception as e:
            self.app_log(f"録音セッションの保存中にエラーが発生しました: {e}\n{traceback.format_exc()}", "ERROR")
            self.gui.show_error_message("保存エラー", f"録音セッションの保存中にエラーが発生しました:\n{e}")

    def initialize_daily_log_file(self):
        """
        日次自動保存が有効な場合、現在の日のログファイルを開くか、日付が変わった場合に新しいファイルに切り替える。
        """
        if not self.daily_auto_save_enabled_var.get():
            # 日次自動保存が無効な場合、開いているファイルを閉じる
            if self.current_daily_file_handle:
                self.app_log(f"日次ログファイル '{self.current_daily_file_path}' を閉じます。", "INFO")
                self.current_daily_file_handle.close()
                self.current_daily_file_handle = None
                self.current_daily_file_path = None
                self.last_checked_date = None
            return

        current_date = date.today()
        daily_log_dir = "transcripts/daily_logs"
        os.makedirs(daily_log_dir, exist_ok=True)
        
        new_file_name = f"{current_date.strftime('%Y-%m-%d')}.txt"
        new_file_path = os.path.join(daily_log_dir, new_file_name)

        # 日付が変わった場合、またはファイルがまだ開かれていない場合
        if self.last_checked_date != current_date or self.current_daily_file_handle is None:
            # 既存のファイルハンドルがあれば閉じる
            if self.current_daily_file_handle:
                self.app_log(f"日次ログファイル '{self.current_daily_file_path}' を閉じます。", "INFO")
                self.current_daily_file_handle.close()
                # 履歴に前日のログサマリーを追加
                if self.current_daily_file_path and self.last_checked_date:
                    daily_log_summary_entry = {
                        "timestamp": datetime.now().strftime("%H:%M:%S"),
                        "type": "daily_log_summary",
                        "date": self.last_checked_date.strftime("%Y-%m-%d"),
                        "file_path": self.current_daily_file_path
                    }
                    self.history_manager.add_history_entry(daily_log_summary_entry)

            try:
                # 新しい日のファイルを追記モードで開く
                self.current_daily_file_handle = open(new_file_path, "a", encoding="utf-8")
                self.current_daily_file_path = new_file_path
                self.last_checked_date = current_date
                self.app_log(f"日次ログファイル '{self.current_daily_file_path}' を開きました。", "INFO")
                # ファイルが新しく作成された場合、ヘッダーを書き込む
                if os.path.getsize(new_file_path) == 0:
                    self.current_daily_file_handle.write(f"--- 日次ログ開始: {current_date.strftime('%Y-%m-%d')} ---\n\n")
            except Exception as e:
                self.app_log(f"日次ログファイルのオープン中にエラーが発生しました: {e}\n{traceback.format_exc()}", "ERROR")
                self.current_daily_file_handle = None
                self.current_daily_file_path = None
                self.last_checked_date = None

    def handle_app_closing(self):
        """アプリケーション終了時の処理。アクティブなセッションや日次ログを保存/閉じる。"""
        if self.is_recording_session_active:
            self.app_log("アプリケーション終了のため、現在の録音セッションを強制的に保存します。", "WARNING")
            self._save_current_session_transcript()
        
        if self.current_daily_file_handle:
            self.app_log(f"アプリケーション終了のため、日次ログファイル '{self.current_daily_file_path}' を閉じます。", "INFO")
            self.current_daily_file_handle.close()
            # 履歴に日次ログサマリーを追加
            if self.current_daily_file_path and self.last_checked_date:
                daily_log_summary_entry = {
                    "timestamp": datetime.now().strftime("%H:%M:%S"),
                    "type": "daily_log_summary",
                    "date": self.last_checked_date.strftime("%Y-%m-%d"),
                    "file_path": self.current_daily_file_path
                }
                self.history_manager.add_history_entry(daily_log_summary_entry)
            self.current_daily_file_handle = None
            self.current_daily_file_path = None
            self.last_checked_date = None

    def update_gui_elements_for_recording_state(self):
        """GUIの録音関連要素の状態を更新する。"""
        if self.daily_auto_save_enabled_var.get():
            self.gui.set_recording_session_button_state("disabled")
            self.gui.update_recording_indicator(False) # 手動録音は無効なのでインジケーターも灰色
            if self.is_recording_session_active: # もし自動保存中に手動録音がアクティブになっていたら停止させる
                self.is_recording_session_active = False
                self.app_log("日次自動保存が有効なため、手動録音セッションを停止しました。", "INFO")
                self._save_current_session_transcript() # 強制停止されたセッションのデータを保存
                self.current_session_start_time = None
                self.current_session_name = ""
                self.current_session_transcript_data = []
        else:
            self.gui.set_recording_session_button_state("normal")
            # 手動録音がアクティブな場合は赤、そうでなければ灰色
            self.gui.update_recording_indicator(self.is_recording_session_active)

