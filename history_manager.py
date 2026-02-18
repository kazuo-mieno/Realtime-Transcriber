import json
import os
import traceback
from datetime import datetime

class HistoryManager:
    """
    アプリケーションの履歴データ（文字起こし、翻訳、セッションサマリー）の
    保存、読み込み、表示、編集を管理するクラス。
    """
    HISTORY_FILE = 'history.json'

    def __init__(self, gui_manager, app_log_func, exclude_words_var, lang_vars):
        """
        HistoryManagerのコンストラクタ。
        Args:
            gui_manager (GUIManager): GUI操作のためのGUIManagerインスタンス。
            app_log_func (function): ログ出力用の関数。
            exclude_words_var (tk.StringVar): 除外ワードを管理するTkinter変数。
            lang_vars (dict): 翻訳言語のTkinter変数を含む辞書。
        """
        self.gui = gui_manager
        self.app_log = app_log_func
        self.exclude_words_var = exclude_words_var
        self.lang_vars = lang_vars # {'lang1': var, 'lang2': var, ...}

        self.history_data = [] # 全履歴データを保持
        self.editing_history_index = None # 現在編集中の履歴項目のインデックス

        self.load_history()
        # GUIマネージャーのメソッドを呼び出してイベントハンドラをバインド
        self.gui.bind_history_selection(self.on_history_select)
        self.gui.bind_history_edit_buttons(self.save_edited_history, self.clear_history_editor)

    def load_history(self):
        """ファイルから履歴データを読み込む。"""
        if os.path.exists(self.HISTORY_FILE):
            try:
                with open(self.HISTORY_FILE, 'r', encoding='utf-8') as f:
                    self.history_data = json.load(f)
                self.app_log(f"履歴を '{self.HISTORY_FILE}' からロードしました。項目数: {len(self.history_data)}", "INFO")
            except json.JSONDecodeError:
                self.app_log("履歴ファイルが破損しています。新しい履歴を作成します。", "ERROR")
                self.history_data = [] # 破損時は空のリストで初期化
            except Exception as e:
                self.app_log(f"履歴のロード中にエラーが発生しました: {e}\n{traceback.format_exc()}", "ERROR")
                self.history_data = []
        else:
            self.app_log("履歴ファイルが見つかりませんでした。新しい履歴を作成します。", "INFO")
            self.history_data = []
        self.update_history_display() # GUIに表示を更新

    def save_history(self):
        """現在の履歴データをファイルに保存する。"""
        try:
            with open(self.HISTORY_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.history_data, f, ensure_ascii=False, indent=4)
            self.app_log(f"履歴を '{self.HISTORY_FILE}' に保存しました。", "INFO")
        except Exception as e:
            self.app_log(f"履歴の保存中にエラーが発生しました: {e}\n{traceback.format_exc()}", "ERROR")

    def add_history_entry(self, entry_data):
        """
        新しい履歴エントリを追加する。
        Args:
            entry_data (dict): 追加する履歴データ（文字起こし、翻訳、タイムスタンプなど）。
        """
        self.history_data.append(entry_data)
        self.save_history()
        self.update_history_display()

    def _apply_exclusion_filter(self, text):
        """設定された除外単語をテキストから削除する。"""
        exclude_words_str = self.exclude_words_var.get()
        if not exclude_words_str:
            return text
        
        exclude_words = [word.strip() for word in exclude_words_str.split(',') if word.strip()]
        
        filtered_text = text
        for word in exclude_words:
            filtered_text = filtered_text.replace(word, "", -1)
        return filtered_text.strip()

    def update_history_display(self, search_query=None):
        """
        履歴表示ウィジェット (Treeview) の内容を更新する。検索クエリがある場合はフィルタリングする。
        Args:
            search_query (str, optional): 検索クエリ。指定しない場合は全表示。
        """
        self.gui.update_history_treeview(self.history_data, search_query)

    def on_history_select(self, event):
        """
        履歴リストで項目が選択されたときに呼び出される。編集エリアにデータをロードする。
        Args:
            event (tk.Event): Tkinterイベントオブジェクト。
        """
        selected_item_iid = self.gui.get_selected_history_item_iid()
        if not selected_item_iid:
            self.clear_history_editor()
            return

        try:
            index = int(selected_item_iid)
            if 0 <= index < len(self.history_data):
                entry = self.history_data[index]
                if entry.get("type") in ["session_summary", "daily_log_summary"]:
                    # セッションサマリーまたは日次ログサマリーの場合は編集不可
                    item_type = "録音セッション" if entry.get("type") == "session_summary" else "日次ログ"
                    name = entry.get("session_name", entry.get("date", "N/A"))
                    start_end_info = ""
                    if entry.get("type") == "session_summary":
                        start_end_info = f"開始時刻: {entry.get('start_time', 'N/A')}\n終了時刻: {entry.get('end_time', 'N/A')}\n"
                    
                    file_path = entry.get("file_path", "N/A")

                    self.gui.show_info_message(f"{item_type}サマリー", 
                                        f"{item_type}名/日付: {name}\n"
                                        f"{start_end_info}"
                                        f"保存ファイル: {file_path}\n\n"
                                        "この項目は編集できません。元のファイルを開きますか？")
                    if self.gui.ask_yes_no_dialog("ファイルを開く", f"{item_type}のテキストファイルを開きますか？"):
                        if file_path and os.path.exists(file_path):
                            os.startfile(file_path) # Windowsの場合
                        else:
                            self.gui.show_error_message("エラー", "ファイルが見つかりません。")
                    self.clear_history_editor() # 編集エリアをクリアして選択解除
                else:
                    self.open_history_editor(index)
            else:
                self.app_log(f"無効な履歴インデックスが選択されました: {index}", "WARNING")
                self.clear_history_editor()
        except ValueError:
            self.app_log(f"履歴リストの選択で無効なID: {selected_item_iid}", "ERROR")
            self.clear_history_editor()

    def open_history_editor(self, index):
        """
        指定されたインデックスの履歴エントリを編集エリアにロードする。
        Args:
            index (int): 編集する履歴エントリのインデックス。
        """
        self.editing_history_index = index
        entry = self.history_data[index]

        # 翻訳テキストウィジェットを動的に再作成し、最新の言語設定を反映
        # 既存のウィジェットを破棄
        # GUIManagerのedit_translation_widgetsは、GUIManagerが管理しているので、
        # ここではGUIManagerのメソッドを呼び出して更新を依頼する
        
        # 編集エリアの親フレームを取得 (edit_source_text_widgetの親がLabelFrame)
        # GUIManagerから直接edit_translation_widgetsを取得し、それを更新する
        # この部分はGUIManagerの責任範囲なので、GUIManagerに任せるべき
        # ただし、HistoryManagerが翻訳言語のTkinter変数にアクセスする必要があるため、
        # lang_varsを渡している。
        
        # GUIManagerのedit_translation_widgetsをクリアし、再構築
        # このロジックはGUIManager内に移動すべきだが、現在の構造ではHistoryManagerから呼び出す
        # GUIManagerに新しいメソッドを追加し、それを呼び出す形にする
        self.gui.rebuild_translation_widgets_in_editor(self.lang_vars)

        # 編集内容をGUIに設定
        self.gui.set_history_editor_content(
            entry.get("source_text", ""),
            entry.get("translations", {})
        )

    def save_edited_history(self):
        """編集エリアの内容を履歴データに保存する。"""
        if self.editing_history_index is None:
            self.gui.show_warning_message("警告", "編集中の履歴項目が選択されていません。")
            return

        try:
            edited_source_text, edited_translations = self.gui.get_edited_history_content()

            self.history_data[self.editing_history_index]["source_text"] = edited_source_text
            self.history_data[self.editing_history_index]["translations"] = edited_translations

            self.app_log(f"履歴項目 {self.editing_history_index} を保存しました。", "INFO")
            self.gui.show_info_message("保存完了", "編集内容を履歴に保存しました。")
            self.clear_history_editor()
            self.update_history_display()
            self.save_history() # 編集後の履歴を保存
        except Exception as e:
            self.app_log(f"履歴の保存中にエラーが発生しました: {e}\n{traceback.format_exc()}", "ERROR")
            self.gui.show_error_message("保存エラー", f"編集内容の保存中にエラーが発生しました:\n{e}")

    def clear_history_editor(self):
        """履歴編集エリアをクリアし、編集モードを終了する。"""
        self.editing_history_index = None
        self.gui.clear_history_editor_widgets()

    def perform_history_search(self):
        """履歴検索を実行する。"""
        query = self.gui.get_history_search_query()
        self.update_history_display(query)

    def get_filtered_display_text(self, output_data):
        """
        出力データから除外フィルターを適用した表示用テキストを生成する。
        Args:
            output_data (dict): 文字起こしと翻訳のデータ。
        Returns:
            tuple: (フィルター適用済み元テキスト, フィルター適用済み翻訳辞書)。
        """
        source_text_display = self._apply_exclusion_filter(output_data["source_text"])
        translations_display = {
            lang: self._apply_exclusion_filter(text)
            for lang, text in output_data["translations"].items()
        }
        return source_text_display, translations_display

