import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import sounddevice as sd
import os
from datetime import datetime

class GUIManager:
    """
    Tkinter GUIの構築、更新、イベントハンドリングを管理するクラス。
    """
    def __init__(self, root_window, font_size_var, source_lang_var, lang1_var, lang2_var, lang3_var, lang4_var, languages_display,
                 open_settings_callback, toggle_stream_callback, save_text_to_file_callback, perform_history_search_callback,
                 toggle_recording_session_callback, app_log_func):
        
        self.root_window = root_window
        self.font_size_var = font_size_var
        self.source_lang_var = source_lang_var
        self.lang1_var = lang1_var
        self.lang2_var = lang2_var
        self.lang3_var = lang3_var
        self.lang4_var = lang4_var
        self.languages_display = languages_display
        self.open_settings_callback = open_settings_callback
        self.toggle_stream_callback = toggle_stream_callback
        self.save_text_to_file_callback = save_text_to_file_callback
        self.perform_history_search_callback = perform_history_search_callback
        self.toggle_recording_session_callback = toggle_recording_session_callback
        self.app_log = app_log_func # LoggingManagerのapp_log関数を受け取る

        # メインGUI要素を保持する変数
        self.main_text_widget = None
        self.log_text_widget = None
        self.start_button = None
        self.audio_activity_indicator = None
        self.vu_meter_canvas = None
        self.history_list_widget = None
        self.history_search_entry = None
        self.edit_source_text_widget = None
        self.edit_translation_widgets = {} # 動的に生成される翻訳テキストウィジェットを保持
        self.save_edit_button = None
        self.cancel_edit_button = None
        self.recording_session_button = None
        self.recording_indicator = None

        self._initialize_main_gui()

    def _initialize_main_gui(self):
        """
        メインGUIウィンドウの要素を初期化し配置するプライベートメソッド。
        """
        root = self.root_window

        # スタイル設定
        style = ttk.Style()
        style.configure('.', font=("Yu Gothic UI", 13))
        style.configure('TLabel', font=("Yu Gothic UI", 13))
        style.configure('TButton', font=("Yu Gothic UI", 13))
        style.configure('TMenubutton', font=("Yu Gothic UI", 13))
        style.configure('Treeview', font=("Yu Gothic UI", 12))
        style.configure('Treeview.Heading', font=("Yu Gothic UI", 12, 'bold'))

        main_frame = ttk.Frame(root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # グリッドレイアウトの設定
        main_frame.grid_rowconfigure(0, weight=0) # 言語選択フレーム
        main_frame.grid_rowconfigure(1, weight=0) # ボタンフレーム
        main_frame.grid_rowconfigure(2, weight=1) # ノートブック (リアルタイム認識 / 履歴)
        main_frame.grid_rowconfigure(3, weight=0) # ログフレーム
        main_frame.grid_columnconfigure(0, weight=1)

        # 言語選択フレーム
        language_selection_frame = ttk.Frame(main_frame)
        language_selection_frame.grid(row=0, column=0, sticky="ew", pady=5)

        ttk.Label(language_selection_frame, text="元言語:").pack(side=tk.LEFT, padx=5)
        ttk.OptionMenu(language_selection_frame, self.source_lang_var, self.source_lang_var.get(), *self.languages_display).pack(side=tk.LEFT, padx=5)

        ttk.Label(language_selection_frame, text="翻訳先1:").pack(side=tk.LEFT, padx=5)
        ttk.OptionMenu(language_selection_frame, self.lang1_var, self.lang1_var.get(), *self.languages_display).pack(side=tk.LEFT, padx=5)

        ttk.Label(language_selection_frame, text="翻訳先2:").pack(side=tk.LEFT, padx=5)
        ttk.OptionMenu(language_selection_frame, self.lang2_var, self.lang2_var.get(), *self.languages_display).pack(side=tk.LEFT, padx=5)
        
        ttk.Label(language_selection_frame, text="翻訳先3:").pack(side=tk.LEFT, padx=5)
        ttk.OptionMenu(language_selection_frame, self.lang3_var, self.lang3_var.get(), *self.languages_display).pack(side=tk.LEFT, padx=5)

        ttk.Label(language_selection_frame, text="翻訳先4:").pack(side=tk.LEFT, padx=5)
        ttk.OptionMenu(language_selection_frame, self.lang4_var, self.lang4_var.get(), *self.languages_display).pack(side=tk.LEFT, padx=5)
        
        # ボタンアクションフレーム
        button_action_frame = ttk.Frame(main_frame)
        button_action_frame.grid(row=1, column=0, sticky="ew", pady=5)
        
        save_text_button = ttk.Button(button_action_frame, text="テキストを保存", command=self.save_text_to_file_callback)
        save_text_button.pack(side=tk.LEFT, padx=5)

        settings_button = ttk.Button(button_action_frame, text="設定", command=self.open_settings_callback)
        settings_button.pack(side=tk.LEFT, padx=5)

        # 録音セッションボタンとインジケーター
        self.recording_session_button = ttk.Button(button_action_frame, text="録音セッション開始", command=self.toggle_recording_session_callback)
        self.recording_session_button.pack(side=tk.LEFT, padx=5)

        self.recording_indicator = tk.Canvas(button_action_frame, width=20, height=20, bg="white", highlightthickness=0)
        self.recording_indicator.pack(side=tk.LEFT, padx=(0, 10))
        self.recording_indicator.create_oval(5, 5, 15, 15, fill="gray", outline="gray", tags="status_circle")


        # ストリーム制御フレーム (右寄せ)
        start_controls_frame = ttk.Frame(button_action_frame)
        start_controls_frame.pack(side=tk.RIGHT, padx=5)

        # VUメーター
        self.vu_meter_canvas = tk.Canvas(start_controls_frame, width=20, height=50, bg="lightgray", highlightthickness=1, relief="ridge")
        self.vu_meter_canvas.pack(side=tk.RIGHT, padx=(0, 10))
        self.vu_meter_canvas.create_rectangle(0, self.vu_meter_canvas.winfo_height(), self.vu_meter_canvas.winfo_width(), self.vu_meter_canvas.winfo_height(), fill="green", tags="level_bar")

        # 音声入力開始/停止ボタン
        self.start_button = ttk.Button(start_controls_frame, text="音声入力開始", command=self.toggle_stream_callback)
        self.start_button.pack(side=tk.RIGHT, padx=5)

        # オーディオアクティビティインジケーター
        self.audio_activity_indicator = tk.Canvas(start_controls_frame, width=20, height=20, bg="white", highlightthickness=0)
        self.audio_activity_indicator.pack(side=tk.RIGHT, padx=(0, 10))
        self.audio_activity_indicator.create_oval(5, 5, 15, 15, fill="gray", outline="gray", tags="status_circle")

        # メインテキスト表示領域と履歴表示領域をNotebookで切り替える
        notebook = ttk.Notebook(main_frame)
        notebook.grid(row=2, column=0, sticky="nsew", pady=10)

        # リアルタイム認識タブ
        main_text_tab_frame = ttk.Frame(notebook)
        notebook.add(main_text_tab_frame, text="リアルタイム認識")

        self.main_text_widget = tk.Text(main_text_tab_frame, wrap="word", font=("Yu Gothic UI", self.font_size_var.get()), state='disabled')
        self.main_text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        text_scrollbar = ttk.Scrollbar(main_text_tab_frame, command=self.main_text_widget.yview)
        text_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.main_text_widget.config(yscrollcommand=text_scrollbar.set)

        # 履歴タブ
        history_tab_frame = ttk.Frame(notebook)
        notebook.add(history_tab_frame, text="履歴")

        # 履歴検索入力とボタンのフレーム
        search_frame = ttk.Frame(history_tab_frame)
        search_frame.pack(fill=tk.X, padx=10, pady=5)

        ttk.Label(search_frame, text="検索:").pack(side=tk.LEFT, padx=(0, 5))
        self.history_search_entry = ttk.Entry(search_frame, width=50)
        self.history_search_entry.pack(side=tk.LEFT, padx=(0, 5), expand=True, fill=tk.X)
        self.history_search_entry.bind("<Return>", lambda event: self.perform_history_search_callback())

        search_button = ttk.Button(search_frame, text="検索", command=self.perform_history_search_callback)
        search_button.pack(side=tk.LEFT, padx=(0, 5))

        # 履歴表示用Treeviewウィジェット
        history_list_frame = ttk.Frame(history_tab_frame)
        history_list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        columns = ("timestamp", "content_preview")
        self.history_list_widget = ttk.Treeview(history_list_frame, columns=columns, show="headings")
        self.history_list_widget.heading("timestamp", text="時刻", anchor=tk.W)
        self.history_list_widget.heading("content_preview", text="内容 (プレビュー)", anchor=tk.W)
        self.history_list_widget.column("timestamp", width=100, stretch=tk.NO)
        self.history_list_widget.column("content_preview", width=400, stretch=tk.YES)

        history_list_scrollbar_y = ttk.Scrollbar(history_list_frame, orient="vertical", command=self.history_list_widget.yview)
        history_list_scrollbar_x = ttk.Scrollbar(history_list_frame, orient="horizontal", command=self.history_list_widget.xview)
        self.history_list_widget.configure(yscrollcommand=history_list_scrollbar_y.set, xscrollcommand=history_list_scrollbar_x.set)

        history_list_scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        history_list_scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.history_list_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 履歴編集エリア
        edit_frame = ttk.LabelFrame(history_tab_frame, text="選択した履歴の編集", padding="10")
        edit_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=5)

        ttk.Label(edit_frame, text="元テキスト:").pack(anchor='w', pady=(5,0))
        self.edit_source_text_widget = tk.Text(edit_frame, wrap="word", height=3, font=("Yu Gothic UI", self.font_size_var.get()), state='disabled')
        self.edit_source_text_widget.pack(fill=tk.X, pady=(0,5))

        # save_edit_button と cancel_edit_button を先に作成・配置する
        self.save_edit_button = ttk.Button(edit_frame, text="保存", state=tk.DISABLED)
        self.save_edit_button.pack(side=tk.LEFT, padx=5)
        self.cancel_edit_button = ttk.Button(edit_frame, text="キャンセル", state=tk.DISABLED)
        self.cancel_edit_button.pack(side=tk.LEFT, padx=5)

        # 翻訳テキスト編集 (動的に追加される可能性のある翻訳言語に対応)
        # rebuild_translation_widgets_in_editor メソッドで動的に再構築される
        # 初期化時に翻訳ウィジェットを生成するために呼び出す
        self.rebuild_translation_widgets_in_editor({
            'lang1': self.lang1_var,
            'lang2': self.lang2_var,
            'lang3': self.lang3_var,
            'lang4': self.lang4_var
        })
        

        # アプリケーションログ表示領域
        log_frame = ttk.LabelFrame(main_frame, text="アプリケーションログ", padding="5")
        log_frame.grid(row=3, column=0, sticky="ew", pady=5)

        self.log_text_widget = tk.Text(log_frame, wrap="word", height=8, font=("Consolas", 10), state='disabled', bg='lightgray')
        self.log_text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        log_scrollbar = ttk.Scrollbar(log_frame, command=self.log_text_widget.yview)
        log_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text_widget.config(yscrollcommand=log_scrollbar.set)

        # ショートカットキーのバインド
        root.bind("<F1>", lambda event: self.toggle_stream_callback())
        root.bind("<F2>", lambda event: self.open_settings_callback())

    def create_scrollable_tab(self, parent_notebook, tab_text):
        """
        Notebook内にスクロール可能なタブフレームを作成する。
        Args:
            parent_notebook (ttk.Notebook): 親となるNotebookウィジェット。
            tab_text (str): タブに表示するテキスト。
        Returns:
            ttk.Frame: スクロール可能なコンテンツフレーム。
        """
        tab_frame = ttk.Frame(parent_notebook)
        parent_notebook.add(tab_frame, text=tab_text)

        canvas = tk.Canvas(tab_frame)
        scrollbar = ttk.Scrollbar(tab_frame, orient="vertical", command=canvas.yview)
        scrollable_content_frame = ttk.Frame(canvas)

        scrollable_content_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(
                scrollregion=canvas.bbox("all")
            )
        )
        canvas_window_id = canvas.create_window((0, 0), window=scrollable_content_frame, anchor="nw",
                                                width=tab_frame.winfo_width())

        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # タブフレームのリサイズに合わせてキャンバス内のフレーム幅を調整
        tab_frame.bind("<Configure>", lambda e: canvas.itemconfigure(canvas_window_id, width=e.width-scrollbar.winfo_width()))
        
        return scrollable_content_frame

    def create_setting_row(self, parent_frame, label_text, var, options=None, is_textarea=False):
        """
        設定項目用のラベルと入力ウィジェット（Entry、OptionMenu、またはTextarea）を作成する。
        Args:
            parent_frame (ttk.Frame): 親となるフレーム。
            label_text (str): ラベルに表示するテキスト。
            var (tk.Variable): 設定値と紐づけるTkinter変数。
            options (list, optional): OptionMenuの選択肢。デフォルトはNone (Entryを使用)。
            is_textarea (bool): Textareaを使用するかどうか。デフォルトはFalse。
        """
        frame = ttk.Frame(parent_frame)
        frame.pack(fill=tk.X, pady=2, padx=5)
        ttk.Label(frame, text=label_text).pack(side=tk.LEFT, padx=5, anchor='w')

        if is_textarea:
            text_widget = tk.Text(frame, wrap="word", height=4, width=40)
            text_widget.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
            def set_text_from_var(*args):
                text_widget.delete('1.0', tk.END)
                text_widget.insert('1.0', var.get())
            
            def set_var_from_text(*args):
                var.set(text_widget.get('1.0', tk.END).strip())

            var.trace_add("write", set_text_from_var)
            text_widget.bind("<KeyRelease>", set_var_from_text)
            text_widget.bind("<FocusOut>", set_var_from_text)
            set_text_from_var() # 初期値を設定
        elif options:
            current_value = var.get()
            # 現在値がオプションリストにない場合、追加して表示
            if current_value not in options and current_value != '':
                options_with_current = [current_value] + [opt for opt in options if opt != current_value]
                ttk.OptionMenu(frame, var, var.get() if var.get() != '' else options_with_current[0], *options_with_current).pack(side=tk.RIGHT, fill=tk.X, expand=True)
            else:
                ttk.OptionMenu(frame, var, var.get(), *options).pack(side=tk.RIGHT, fill=tk.X, expand=True)
        else:
            entry = ttk.Entry(frame, textvariable=var)
            entry.pack(side=tk.RIGHT, fill=tk.X, expand=True)

    def browse_directory(self, var):
        """
        フォルダ選択ダイアログを開き、選択されたパスをTkinter変数に設定する。
        Args:
            var (tk.StringVar): 選択されたパスを設定するTkinter変数。
        """
        folder_path = filedialog.askdirectory(title="モデルが保存されているフォルダを選択")
        if folder_path:
            var.set(folder_path)

    def browse_audio_file(self, var):
        """
        音声ファイル選択ダイアログを開き、選択されたパスをTkinter変数に設定する。
        Args:
            var (tk.StringVar): 選択されたパスを設定するTkinter変数。
        """
        file_path = filedialog.askopenfilename(
            title="音声ファイルを選択",
            filetypes=[("Audio files", "*.wav *.mp3 *.flac"), ("All files", "*.*")]
        )
        if file_path:
            var.set(file_path)

    def open_settings_window(self, existing_setting_window, app_log_func,
                      font_size_var, vad_var, min_volume_var, silent_limit_var,
                      post_wait_var, model_size_var, noise_suppression_var, device_var,
                      source_lang_var, lang1_var, lang2_var, lang3_var, lang4_var,
                      sample_rate_var, frame_duration_var, min_audio_buffer_len_var,
                      audio_device_id_var, m2m_model_name_var, max_text_lines_var,
                      whisper_local_path_var, m2m_local_path_var,
                      overlap_speech_mode_var, diarization_mode_var,
                      pyannote_model_var, tts_enabled_var,
                      audio_input_mode_var, audio_file_path_var,
                      custom_vocabulary_var,
                      exclude_words_var,
                      daily_auto_save_enabled_var,
                      languages_display, save_settings_callback):
        """
        設定ウィンドウを開く。複数のタブで詳細設定項目を表示する。
        Args:
            existing_setting_window (tk.Toplevel): 既存の設定ウィンドウインスタンス (あれば)。
            app_log_func (function): ログ出力用の関数。
            (以下、設定項目に対応するTkinter変数とコールバック関数)
        Returns:
            tk.Toplevel: 新しい設定ウィンドウインスタンス。
        """
        if existing_setting_window is not None and existing_setting_window.winfo_exists():
            existing_setting_window.focus_set()
            return existing_setting_window

        setting_window = tk.Toplevel(self.root_window)
        setting_window.title("設定")
        setting_window.geometry("500x840+0+0")

        main_settings_frame = ttk.Frame(setting_window, padding="10")
        main_settings_frame.pack(fill=tk.BOTH, expand=True)

        notebook = ttk.Notebook(main_settings_frame)
        notebook.pack(fill=tk.BOTH, expand=True, pady=5)

        # 各設定タブの作成
        general_scrollable_frame = self.create_scrollable_tab(notebook, '一般設定')
        audio_input_scrollable_frame = self.create_scrollable_tab(notebook, '音声入力設定')
        model_settings_scrollable_frame = self.create_scrollable_tab(notebook, 'モデル設定')
        text_processing_scrollable_frame = self.create_scrollable_tab(notebook, 'テキスト処理設定')


        # --- 一般設定ページ ---
        self.create_setting_row(general_scrollable_frame, "フォントサイズ:", font_size_var,
                            options=[8, 10, 12, 14, 15, 16, 18, 20, 24, 28, 32])
        self.create_setting_row(general_scrollable_frame, "認識後の待機時間 (秒):", post_wait_var,
                            options=[0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.2, 1.5, 2.0])
        self.create_setting_row(general_scrollable_frame, "最大表示行数 (0で無制限):", max_text_lines_var,
                            options=[0, 50, 100, 150, 200, 300, 500])
        
        ttk.Checkbutton(general_scrollable_frame, text="音声合成 (TTS) を有効にする", variable=tts_enabled_var).pack(pady=5, anchor='w', padx=5)
        ttk.Checkbutton(general_scrollable_frame, text="会話を毎日自動保存する", variable=daily_auto_save_enabled_var).pack(pady=5, anchor='w', padx=5)


        # --- 音声入力設定ページ ---
        input_mode_frame = ttk.Frame(audio_input_scrollable_frame)
        input_mode_frame.pack(pady=5, padx=5, anchor="w")
        ttk.Label(input_mode_frame, text="音声入力モード:").pack(side="left", padx=(0, 10))
        ttk.Radiobutton(input_mode_frame, text="マイク", variable=audio_input_mode_var, value="マイク").pack(side="left")
        ttk.Radiobutton(input_mode_frame, text="ファイル", variable=audio_input_mode_var, value="ファイル").pack(side="left")

        file_path_frame = ttk.Frame(audio_input_scrollable_frame)
        file_path_frame.pack(fill=tk.X, pady=2, padx=5)
        ttk.Label(file_path_frame, text="音声ファイルパス:").pack(side=tk.LEFT, padx=5, anchor='w')
        file_entry = ttk.Entry(file_path_frame, textvariable=audio_file_path_var)
        file_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        file_path_button = ttk.Button(file_path_frame, text="参照...", command=lambda: self.browse_audio_file(audio_file_path_var))
        file_path_button.pack(side=tk.RIGHT, padx=5)


        try:
            available_devices = ["デフォルト"] + [f"{i}: {d['name']}" for i, d in enumerate(sd.query_devices()) if d['max_input_channels'] > 0]
        except Exception as e:
            messagebox.showerror("オーディオデバイスエラー", f"オーディオデバイスの取得に失敗しました: {e}\nデフォルトデバイスのみ選択可能です。")
            app_log_func(f"オーディオデバイスの取得に失敗しました: {e}", "ERROR")
            available_devices = ["デフォルト"]

        if audio_device_id_var.get() not in available_devices:
            audio_device_id_var.set("デフォルト")
        self.create_setting_row(audio_input_scrollable_frame, "オーディオ入力デバイス:", audio_device_id_var, options=available_devices)

        self.create_setting_row(audio_input_scrollable_frame, "サンプルレート (Hz):", sample_rate_var,
                            options=[8000, 16000, 32000, 48000])
        # 修正: frame_durationの選択肢をwebrtcvadがサポートする値に限定
        self.create_setting_row(audio_input_scrollable_frame, "フレームデュレーション (ms):", frame_duration_var,
                            options=[10, 20, 30])
        ttk.Checkbutton(audio_input_scrollable_frame, text="ノイズ抑制を有効にする", variable=noise_suppression_var).pack(pady=5, anchor='w', padx=5)
        self.create_setting_row(audio_input_scrollable_frame, "VADモード (0:無効, 1-3:厳格->寛容):", vad_var,
                            options=[0, 1, 2, 3])
        self.create_setting_row(audio_input_scrollable_frame, "最小音量:", min_volume_var,
                            options=[100, 200, 300, 400, 500, 600, 800, 1000, 1500, 2000])
        self.create_setting_row(audio_input_scrollable_frame, "無音判定フレーム数 (x フレームデュレーション ms):", silent_limit_var,
                            options=[5, 10, 15, 20, 25, 30, 40, 50])
        self.create_setting_row(audio_input_scrollable_frame, "最小オーディオバッファ長 (秒):", min_audio_buffer_len_var,
                            options=[0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0])
        
        ttk.Separator(audio_input_scrollable_frame, orient='horizontal').pack(fill='x', pady=10, padx=5)
        ttk.Label(audio_input_scrollable_frame, text="同時発話設定:", font=("Yu Gothic UI", 13, "bold")).pack(pady=(0, 5), anchor='w', padx=5)
        
        ttk.Checkbutton(audio_input_scrollable_frame, text="短い音声の重なりを許容する", variable=overlap_speech_mode_var).pack(pady=5, anchor='w', padx=5)

        diarization_frame = ttk.Frame(audio_input_scrollable_frame)
        diarization_frame.pack(pady=5, padx=5, anchor="w")
        ttk.Label(diarization_frame, text="話者分離モード:").pack(side="left", padx=(0, 10))
        ttk.Radiobutton(diarization_frame, text="無効", variable=diarization_mode_var, value="無効").pack(side="left")
        ttk.Radiobutton(diarization_frame, text="有効", variable=diarization_mode_var, value="有効").pack(side="left")


        # --- モデル設定ページ ---
        self.create_setting_row(model_settings_scrollable_frame, "Whisperモデルサイズ:", model_size_var,
                            options=["tiny", "base", "small", "medium", "large-v2", "large-v3"])
        self.create_setting_row(model_settings_scrollable_frame, "処理デバイス:", device_var,
                            options=["自動", "GPU", "CPU", "Intel GPU (ONEAPI)"]) # Intel GPUオプション追加
        self.create_setting_row(model_settings_scrollable_frame, "M2M100モデル名:", m2m_model_name_var,
                            options=["facebook/m2m100_1.2B", "facebook/m2m100_418M"])
        
        self.create_setting_row(model_settings_scrollable_frame, "Pyannoteモデル名:", pyannote_model_var,
                            options=["pyannote/speaker-diarization-3.1", "pyannote/speaker-diarization@2.1"])

        ttk.Separator(model_settings_scrollable_frame, orient='horizontal').pack(fill='x', pady=10, padx=5)
        ttk.Label(model_settings_scrollable_frame, text="モデルローカルパス設定:", font=("Yu Gothic UI", 13, "bold")).pack(pady=(0, 5), anchor='w', padx=5)

        whisper_path_frame = ttk.Frame(model_settings_scrollable_frame)
        whisper_path_frame.pack(fill=tk.X, pady=2, padx=5)
        ttk.Label(whisper_path_frame, text="Whisperモデルローカルパス:").pack(side=tk.LEFT, padx=5, anchor='w')
        whisper_entry = ttk.Entry(whisper_path_frame, textvariable=whisper_local_path_var)
        whisper_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        whisper_path_button = ttk.Button(whisper_path_frame, text="参照...", command=lambda: self.browse_directory(whisper_local_path_var))
        whisper_path_button.pack(side=tk.RIGHT, padx=5)

        m2m_path_frame = ttk.Frame(model_settings_scrollable_frame)
        m2m_path_frame.pack(fill=tk.X, pady=2, padx=5)
        ttk.Label(m2m_path_frame, text="M2M100モデルローカルパス:").pack(side=tk.LEFT, padx=5, anchor='w')
        m2m_entry = ttk.Entry(m2m_path_frame, textvariable=m2m_local_path_var)
        m2m_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        m2m_path_button = ttk.Button(m2m_path_frame, text="参照...", command=lambda: self.browse_directory(m2m_local_path_var))
        m2m_path_button.pack(side=tk.RIGHT, padx=5)

        # --- テキスト処理設定ページ ---
        ttk.Label(text_processing_scrollable_frame, text="カスタム語彙/固有名詞 (カンマ区切り):", font=("Yu Gothic UI", 13, "bold")).pack(pady=(10, 5), anchor='w', padx=5)
        self.create_setting_row(text_processing_scrollable_frame, "", custom_vocabulary_var, is_textarea=True)
        ttk.Label(text_processing_scrollable_frame, text="例: 5RBK, 入れ込みさん, 交換").pack(pady=(0, 5), anchor='w', padx=5)

        ttk.Separator(text_processing_scrollable_frame, orient='horizontal').pack(fill='x', pady=10, padx=5)
        ttk.Label(text_processing_scrollable_frame, text="除外する文字/単語 (カンマ区切り):", font=("Yu Gothic UI", 13, "bold")).pack(pady=(0, 5), anchor='w', padx=5)
        self.create_setting_row(text_processing_scrollable_frame, "", exclude_words_var, is_textarea=True)
        ttk.Label(text_processing_scrollable_frame, text="例: あー, えっと, うん").pack(pady=(0, 5), anchor='w', padx=5)


        save_button = ttk.Button(main_settings_frame, text="設定を適用して保存",
                                 command=lambda: [save_settings_callback(), messagebox.showinfo("情報", "設定を保存しました。\n変更を反映するには、音声入力を一度停止し、再度開始してください。", parent=setting_window)])
        save_button.pack(fill=tk.X, pady=10)
        
        return setting_window

    def update_vu_meter(self, level):
        """
        VUメーターの表示を更新する。
        Args:
            level (float): 0.0 (無音) から 1.0 (最大音量) の正規化されたRMS値。
        """
        if not self.vu_meter_canvas or not self.vu_meter_canvas.winfo_exists():
            return

        canvas_height = self.vu_meter_canvas.winfo_height()
        canvas_width = self.vu_meter_canvas.winfo_width()
        
        bar_height = int(level * canvas_height)
        
        color = "green"
        if level > 0.3:
            color = "yellow"
        if level > 0.6:
            color = "red"

        self.vu_meter_canvas.delete("level_bar")
        self.vu_meter_canvas.create_rectangle(0, canvas_height - bar_height, canvas_width, canvas_height, fill=color, outline=color, tags="level_bar")

    def update_log_display(self, log_data):
        """
        GUIのログ表示領域を更新する。
        Args:
            log_data (dict): ログメッセージ、レベル、タイムスタンプを含む辞書。
        """
        if not self.log_text_widget or not self.log_text_widget.winfo_exists():
            return

        timestamp = log_data.get("timestamp", datetime.now().strftime("%H:%M:%S"))
        level = log_data.get("level", "INFO")
        message = log_data.get("message", "不明なログメッセージ")
        
        if level == "DEBUG":
            return
        
        self.log_text_widget.config(state='normal')
        self.log_text_widget.insert(tk.END, f"[{timestamp}] [{level}] {message}\n")
        
        # 特定のログメッセージにタグを適用して色付け
        if "オーディオ入力プロセス開始" in message or "ファイルからの音声入力プロセス開始" in message:
            self.log_text_widget.tag_config("ready_to_speak_log", foreground="darkgreen", font=("Consolas", 10, "bold"))
            self.log_text_widget.tag_add("ready_to_speak_log", "end-2l", "end-1l")
        
        if "すべてのモデルのロードが完了しました。" in message:
            if self.start_button:
                self.start_button.config(state=tk.NORMAL)
                self.set_start_button_text("音声入力停止")
            self.log_text_widget.tag_config("model_ready_log", foreground="blue", font=("Consolas", 10, "bold"))
            self.log_text_widget.tag_add("model_ready_log", "end-2l", "end-1l")

        if level == "ERROR":
            self.log_text_widget.tag_config("error_log", foreground="red")
            self.log_text_widget.tag_add("error_log", "end-2l", "end-1l") 
        elif level == "WARNING":
            self.log_text_widget.tag_config("warning_log", foreground="orange")
            self.log_text_widget.tag_add("warning_log", "end-2l", "end-1l")
        self.log_text_widget.see(tk.END) # 最新のログが表示されるようにスクロール
        self.log_text_widget.config(state='disabled')

    def update_audio_activity_indicator(self, is_speech_detected):
        """
        オーディオアクティビティインジケーターを更新する。
        Args:
            is_speech_detected (bool): 音声が検出されたかどうか。
        """
        if not self.audio_activity_indicator or not self.audio_activity_indicator.winfo_exists():
            return
        if is_speech_detected:
            self.audio_activity_indicator.itemconfig("status_circle", fill="red", outline="red") 
        else:
            self.audio_activity_indicator.itemconfig("status_circle", fill="gray", outline="gray")

    def set_start_button_text(self, text):
        """
        開始/停止ボタンのテキストを設定する。
        Args:
            text (str): ボタンに表示するテキスト。
        """
        if self.start_button and self.start_button.winfo_exists():
            self.start_button.config(text=text)

    def set_start_button_state(self, state):
        """
        開始/停止ボタンの状態を設定する。
        Args:
            state (str): ボタンの状態 (tk.NORMAL または tk.DISABLED)。
        """
        if self.start_button and self.start_button.winfo_exists():
            self.start_button.config(state=state)

    def set_recording_session_button_state(self, state):
        """
        録音セッションボタンの状態を設定する。
        Args:
            state (str): ボタンの状態 (tk.NORMAL または tk.DISABLED)。
        """
        if self.recording_session_button and self.recording_session_button.winfo_exists():
            self.recording_session_button.config(state=state)

    def update_recording_indicator(self, is_active):
        """
        録音インジケーターの色を更新する。
        Args:
            is_active (bool): 録音セッションがアクティブかどうか。
        """
        if self.recording_indicator and self.recording_indicator.winfo_exists():
            if is_active:
                self.recording_indicator.itemconfig("status_circle", fill="red", outline="red")
            else:
                self.recording_indicator.itemconfig("status_circle", fill="gray", outline="gray")

    def clear_main_text_widget(self):
        """メインテキストウィジェットの内容をクリアする。"""
        if self.main_text_widget and self.main_text_widget.winfo_exists():
            self.main_text_widget.config(state='normal')
            self.main_text_widget.delete('1.0', tk.END)
            self.main_text_widget.config(state='disabled')

    def append_to_main_text_widget(self, text, tags=None):
        """
        メインテキストウィジェットにテキストを追加する。
        Args:
            text (str): 追加するテキスト。
            tags (tuple, optional): テキストに適用するタグ。
        """
        if self.main_text_widget and self.main_text_widget.winfo_exists():
            self.main_text_widget.config(state='normal')
            if tags:
                self.main_text_widget.insert(tk.END, text, tags)
            else:
                self.main_text_widget.insert(tk.END, text)
            self.main_text_widget.see(tk.END)
            self.main_text_widget.config(state='disabled')

    def configure_main_text_widget_font(self, font_size):
        """
        メインテキストウィジェットのフォントサイズを設定する。
        Args:
            font_size (int): 新しいフォントサイズ。
        """
        if self.main_text_widget and self.main_text_widget.winfo_exists():
            self.main_text_widget.config(font=("Yu Gothic UI", font_size))

    def update_history_treeview(self, history_data, search_query=None):
        """
        履歴表示ウィジェット (Treeview) の内容を更新する。検索クエリがある場合はフィルタリングする。
        Args:
            history_data (list): 表示する履歴データのリスト。
            search_query (str, optional): 検索クエリ。
        """
        if not self.history_list_widget or not self.history_list_widget.winfo_exists():
            return

        for item in self.history_list_widget.get_children():
            self.history_list_widget.delete(item)

        display_data = history_data
        if search_query:
            search_query_lower = search_query.lower()
            display_data = [
                entry for entry in history_data
                if entry.get("type") not in ["session_summary", "daily_log_summary"] and (
                    search_query_lower in entry.get("source_text", "").lower() or
                    any(search_query_lower in v.lower() for v in entry.get("translations", {}).values())
                ) or (
                    entry.get("type") == "session_summary" and search_query_lower in entry.get("session_name", "").lower()
                ) or (
                    entry.get("type") == "daily_log_summary" and search_query_lower in entry.get("date", "").lower()
                )
            ]

        for i, entry in enumerate(display_data):
            timestamp = entry.get("timestamp", "")
            if entry.get("type") == "session_summary":
                session_name = entry.get("session_name", "不明なセッション")
                start_time = entry.get("start_time", "N/A")
                end_time = entry.get("end_time", "N/A")
                file_path = entry.get("file_path", "N/A")
                summary_text = f"録音セッション: {session_name} ({start_time} - {end_time}) -> {os.path.basename(file_path)}"
                self.history_list_widget.insert('', 'end', iid=str(i),
                                                values=(timestamp, summary_text),
                                                tags=(str(i), "session_summary"))
            elif entry.get("type") == "daily_log_summary":
                log_date = entry.get("date", "N/A")
                file_path = entry.get("file_path", "N/A")
                summary_text = f"日次ログ: {log_date} -> {os.path.basename(file_path)}"
                self.history_list_widget.insert('', 'end', iid=str(i),
                                                values=(timestamp, summary_text),
                                                tags=(str(i), "daily_log_summary"))
            else:
                source_text_preview = entry.get("source_text", "")[:50] + "..." if len(entry.get("source_text", "")) > 50 else entry.get("source_text", "")
                self.history_list_widget.insert('', 'end', iid=str(i),
                                                values=(timestamp, source_text_preview),
                                                tags=(str(i),))

    def get_history_search_query(self):
        """
        履歴検索エントリーの現在のクエリを取得する。
        Returns:
            str: 検索クエリ文字列。
        """
        if self.history_search_entry and self.history_search_entry.winfo_exists():
            return self.history_search_entry.get()
        return ""

    def set_history_editor_content(self, source_text, translations):
        """
        履歴編集エリアに内容を設定する。
        Args:
            source_text (str): 元テキスト。
            translations (dict): 翻訳テキストの辞書。
        """
        if not self.edit_source_text_widget or not self.edit_source_text_widget.winfo_exists():
            return

        self.edit_source_text_widget.config(state='normal')
        self.edit_source_text_widget.delete('1.0', tk.END)
        self.edit_source_text_widget.insert('1.0', source_text)
        self.edit_source_text_widget.config(state='normal')

        # 翻訳テキストウィジェットを更新
        for lang_key, text_widget in self.edit_translation_widgets.items():
            text_widget.config(state='normal')
            text_widget.delete('1.0', tk.END)
            text_widget.insert('1.0', translations.get(lang_key, ""))
            text_widget.config(state='normal')
        
        self.save_edit_button.config(state=tk.NORMAL)
        self.cancel_edit_button.config(state=tk.NORMAL)

    def get_edited_history_content(self):
        """
        履歴編集エリアから編集された内容を取得する。
        Returns:
            tuple: (編集された元テキスト, 編集された翻訳テキストの辞書)。
        """
        edited_source_text = self.edit_source_text_widget.get('1.0', tk.END).strip()
        edited_translations = {}
        for lang_key, text_widget in self.edit_translation_widgets.items():
            edited_translations[lang_key] = text_widget.get('1.0', tk.END).strip()
        return edited_source_text, edited_translations

    def clear_history_editor_widgets(self):
        """履歴編集エリアのウィジェットをクリアし、無効にする。"""
        if not self.edit_source_text_widget or not self.edit_source_text_widget.winfo_exists():
            return

        self.edit_source_text_widget.config(state='normal')
        self.edit_source_text_widget.delete('1.0', tk.END)
        self.edit_source_text_widget.config(state='disabled')

        for lang_key, text_widget in self.edit_translation_widgets.items():
            text_widget.config(state='normal')
            text_widget.delete('1.0', tk.END)
            text_widget.config(state='disabled')

        self.save_edit_button.config(state=tk.DISABLED)
        self.cancel_edit_button.config(state=tk.DISABLED)
        # 履歴リストの選択を解除
        if self.history_list_widget and self.history_list_widget.winfo_exists():
            self.history_list_widget.selection_remove(self.history_list_widget.selection())

    def bind_history_selection(self, callback):
        """
        履歴リストの選択イベントにコールバックをバインドする。
        Args:
            callback (function): 選択時に呼び出される関数。
        """
        if self.history_list_widget:
            self.history_list_widget.bind('<<TreeviewSelect>>', callback)

    def bind_history_edit_buttons(self, save_callback, cancel_callback):
        """
        履歴編集ボタンにコールバックをバインドする。
        Args:
            save_callback (function): 保存ボタンクリック時に呼び出される関数。
            cancel_callback (function): キャンセルボタンクリック時に呼び出される関数。
        """
        if self.save_edit_button:
            self.save_edit_button.config(command=save_callback)
        if self.cancel_edit_button:
            self.cancel_edit_button.config(command=cancel_callback)

    def show_info_message(self, title, message):
        """
        情報メッセージボックスを表示する。
        Args:
            title (str): メッセージボックスのタイトル。
            message (str): 表示するメッセージ。
        """
        messagebox.showinfo(title, message, parent=self.root_window)

    def show_error_message(self, title, message):
        """
        エラーメッセージボックスを表示する。
        Args:
            title (str): メッセージボックスのタイトル。
            message (str): 表示するメッセージ。
        """
        messagebox.showerror(title, message, parent=self.root_window)

    def ask_string_dialog(self, title, prompt):
        """
        文字列入力ダイアログを表示する。
        Args:
            title (str): ダイアログのタイトル。
            prompt (str): プロンプトメッセージ。
        Returns:
            str: ユーザーが入力した文字列、またはNone（キャンセルされた場合）。
        """
        return simpledialog.askstring(title, prompt, parent=self.root_window)

    def ask_yes_no_dialog(self, title, prompt):
        """
        Yes/Noダイアログを表示する。
        Args:
            title (str): ダイアログのタイトル。
            prompt (str): プロンプトメッセージ。
        Returns:
            bool: Yesが選択された場合はTrue、Noが選択された場合はFalse。
        """
        return messagebox.askyesno(title, prompt, parent=self.root_window)

    def get_selected_history_item_iid(self):
        """
        現在選択されている履歴アイテムのIID (Internal ID) を取得する。
        Returns:
            str or None: 選択されているアイテムのIID、またはNone。
        """
        selected_items = self.history_list_widget.selection()
        return selected_items[0] if selected_items else None

    # GUIウィジェットへの直接アクセスが必要な場合に備えてゲッターメソッドを提供
    def get_main_text_widget(self):
        return self.main_text_widget

    def get_log_text_widget(self):
        return self.log_text_widget

    def get_start_button(self):
        return self.start_button

    def get_audio_activity_indicator(self):
        return self.audio_activity_indicator

    def get_vu_meter_canvas(self):
        return self.vu_meter_canvas

    def get_history_list_widget(self):
        return self.history_list_widget

    def get_history_search_entry_widget(self):
        return self.history_search_entry

    def get_edit_source_text_widget(self):
        return self.edit_source_text_widget

    def get_edit_translation_widgets(self):
        return self.edit_translation_widgets

    def get_save_edit_button(self):
        return self.save_edit_button

    def get_cancel_edit_button(self):
        return self.cancel_edit_button

    def get_recording_session_button(self):
        return self.recording_session_button

    def get_recording_indicator(self):
        return self.recording_indicator

    def rebuild_translation_widgets_in_editor(self, lang_vars):
        """
        履歴編集エリアの翻訳テキストウィジェットを動的に再構築する。
        Args:
            lang_vars (dict): Tkinter StringVarの辞書、キーは'lang1', 'lang2'など。
        """
        # 既存の翻訳ウィジェットを全て破棄
        for widget in self.edit_translation_widgets.values():
            if widget.winfo_exists(): # ウィジェットが存在するか確認
                widget.destroy()
        self.edit_translation_widgets.clear()

        # 編集エリアの親フレームを取得 (edit_source_text_widgetの親がLabelFrame)
        edit_frame = self.edit_source_text_widget.master

        # 新しい翻訳ウィジェットを作成
        translation_lang_vars = [lang_vars['lang1'].get(), lang_vars['lang2'].get(), 
                                 lang_vars['lang3'].get(), lang_vars['lang4'].get()]
        
        # ボタンが既に存在し、かつパックされている可能性がある場合のみ pack_forget を呼び出す
        if self.save_edit_button and self.save_edit_button.winfo_ismapped():
            self.save_edit_button.pack_forget()
        if self.cancel_edit_button and self.cancel_edit_button.winfo_ismapped():
            self.cancel_edit_button.pack_forget()

        # 翻訳ウィジェットを挿入
        for lang_key in translation_lang_vars:
            if lang_key != "翻訳しない" and lang_key != "":
                ttk.Label(edit_frame, text=f"{lang_key} 翻訳:").pack(anchor='w', pady=(5,0))
                text_widget = tk.Text(edit_frame, wrap="word", height=2, font=("Yu Gothic UI", self.font_size_var.get()), state='disabled')
                text_widget.pack(fill=tk.X, pady=(0,5))
                self.edit_translation_widgets[lang_key] = text_widget
        
        # ボタンを再配置
        self.save_edit_button.pack(side=tk.LEFT, padx=5)
        self.cancel_edit_button.pack(side=tk.LEFT, padx=5)

