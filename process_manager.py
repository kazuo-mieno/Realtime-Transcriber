import multiprocessing
import queue
import torch
import traceback

# 自作モジュールのインポート
import audio_processor
import model_processor
import diarization_processor
import tts_processor
import file_audio_processor

class ProcessManager:
    """
    アプリケーションのマルチプロセス（音声入力、モデル処理、話者分離、TTS）の
    開始、停止、およびプロセス間通信キューの管理を行うクラス。
    """
    def __init__(self, app_log_func):
        """
        ProcessManagerのコンストラクタ。
        Args:
            app_log_func (function): ログ出力用の関数。
        """
        self.app_log = app_log_func
        self.stop_event = multiprocessing.Event()

        # プロセスとキューの参照を保持する変数
        self.audio_proc = None
        self.diarization_proc = None
        self.model_proc = None
        self.tts_proc = None

        self.audio_q = None # マイク/ファイル -> モデル
        self.audio_q_diarization = None # マイク/ファイル -> 話者分離
        self.diarization_q_model = None # 話者分離 -> モデル
        self.text_q = None # モデル -> GUI
        self.vad_status_queue = None # 音声入力 -> GUI (VADステータス)
        self.audio_level_queue = None # 音声入力 -> GUI (VUメーター)
        self.tts_queue = None # GUI -> TTS

        # Intel GPU (XPU) のための条件付きインポート
        try:
            import intel_extension_for_pytorch as ipex
            self._IPEX_AVAILABLE = True
        except ImportError:
            self._IPEX_AVAILABLE = False

    def start_processes(self, app_config):
        """
        設定に基づいて必要なマルチプロセスを開始する。
        Args:
            app_config (dict): アプリケーションの設定辞書。
        Returns:
            tuple: 開始されたキューの辞書と、ストップイベント。
        """
        self.app_log("プロセス開始中...", "INFO")
        
        # 既存のプロセスがあれば停止（安全のため）
        self.stop_processes()

        self.stop_event.clear() # イベントをクリアして、新しいプロセスが実行できるようにする

        # キューを初期化
        self.text_q = multiprocessing.Queue()
        self.audio_level_queue = multiprocessing.Queue(maxsize=1) # VUメーターは最新の値のみで良い
        self.tts_queue = multiprocessing.Queue()

        # デバイスの決定ロジック (Intel GPU対応)
        actual_device = "cpu"
        selected_device_setting = app_config['device']
        
        if selected_device_setting == "GPU": # NVIDIA CUDA
            if torch.cuda.is_available():
                actual_device = "cuda"
            else:
                self.app_log("GPU (CUDA) が選択されましたが、CUDAは利用できません。CPUを使用します。", "WARNING")
                actual_device = "cpu"
        elif selected_device_setting == "Intel GPU (ONEAPI)": # Intel ONEAPI
            if self._IPEX_AVAILABLE:
                try:
                    if ipex.xpu.is_available():
                        actual_device = "xpu" # Intel GPUはPyTorchで 'xpu' デバイスとして認識される
                    else:
                        self.app_log("Intel GPU (ONEAPI) が選択されましたが、Intel GPU (XPU) は利用できません。CPUを使用します。", "WARNING")
                        actual_device = "cpu"
                except Exception as e:
                    self.app_log(f"Intel GPU (ONEAPI) のチェック中にエラーが発生しました: {e}。CPUを使用します。", "ERROR")
                    actual_device = "cpu"
            else:
                self.app_log("Intel GPU (ONEAPI) が選択されましたが、'intel-extension-for-pytorch' がインストールされていません。CPUを使用します。", "WARNING")
                actual_device = "cpu"
        elif selected_device_setting == "CPU":
            actual_device = "cpu"
        elif selected_device_setting == "自動":
            if torch.cuda.is_available():
                actual_device = "cuda"
            elif self._IPEX_AVAILABLE:
                try:
                    if ipex.xpu.is_available():
                        actual_device = "xpu"
                    else:
                        actual_device = "cpu"
                except Exception as e:
                    self.app_log(f"自動デバイス選択中にIntel GPUのチェックでエラーが発生しました: {e}。CPUを使用します。", "ERROR")
                    actual_device = "cpu"
            else:
                actual_device = "cpu"
            self.app_log(f"自動デバイス選択: {actual_device} を使用します。", "INFO")
        
        app_config['actual_device'] = actual_device # 実際のデバイス設定をconfigに格納

        if app_config['audio_input_mode'] == "マイク":
            self.app_log("マイク入力モードでプロセスを開始します。", "INFO")
            if app_config['diarization_mode'] == "有効":
                self.app_log("話者分離モードを有効にしてプロセスを開始します。", "INFO")
                self.audio_q_diarization = multiprocessing.Queue()
                self.diarization_q_model = multiprocessing.Queue()
                self.vad_status_queue = multiprocessing.Queue(maxsize=1)

                self.audio_proc = multiprocessing.Process(
                    target=audio_processor.audio_input_process,
                    args=(self.audio_q_diarization, app_config, self.stop_event, self.app_log, self.vad_status_queue, self.audio_level_queue)
                )
                self.diarization_proc = multiprocessing.Process(
                    target=diarization_processor.diarization_processing_process,
                    args=(self.audio_q_diarization, self.diarization_q_model, app_config, self.stop_event, self.app_log)
                )
                self.model_proc = multiprocessing.Process(
                    target=model_processor.model_processing_process,
                    args=(self.diarization_q_model, self.text_q, app_config, self.stop_event, self.app_log)
                )

                self.audio_proc.start()
                self.diarization_proc.start()
                self.model_proc.start()

            else:
                self.app_log("通常の音声認識モード (マイク入力) でプロセスを開始します。", "INFO")
                self.audio_q = multiprocessing.Queue()
                self.vad_status_queue = multiprocessing.Queue(maxsize=1)

                self.audio_proc = multiprocessing.Process(target=audio_processor.audio_input_process, args=(self.audio_q, app_config, self.stop_event, self.app_log, self.vad_status_queue, self.audio_level_queue))
                self.model_proc = multiprocessing.Process(target=model_processor.model_processing_process, args=(self.audio_q, self.text_q, app_config, self.stop_event, self.app_log))
                
                self.audio_proc.start()
                self.model_proc.start()
        
        elif app_config['audio_input_mode'] == "ファイル":
            self.app_log("ファイル入力モードでプロセスを開始します。", "INFO")
            if not app_config['audio_file_path']:
                self.app_log("ファイル入力モードが選択されていますが、音声ファイルパスが指定されていません。", "ERROR")
                return None # エラーを呼び出し元に通知
                
            if app_config['diarization_mode'] == "有効":
                self.app_log("話者分離モードを有効にしてプロセスを開始します。", "INFO")
                self.audio_q_diarization = multiprocessing.Queue()
                self.diarization_q_model = multiprocessing.Queue()
                self.vad_status_queue = multiprocessing.Queue(maxsize=1)

                self.audio_proc = multiprocessing.Process(
                    target=file_audio_processor.file_audio_input_process,
                    args=(self.audio_q_diarization, app_config, self.stop_event, self.app_log, self.vad_status_queue, self.audio_level_queue)
                )
                self.diarization_proc = multiprocessing.Process(
                    target=diarization_processor.diarization_processing_process,
                    args=(self.audio_q_diarization, self.diarization_q_model, app_config, self.stop_event, self.app_log)
                )
                self.model_proc = multiprocessing.Process(
                    target=model_processor.model_processing_process,
                    args=(self.diarization_q_model, self.text_q, app_config, self.stop_event, self.app_log)
                )

                self.audio_proc.start()
                self.diarization_proc.start()
                self.model_proc.start()

            else:
                self.app_log("通常の音声認識モード (ファイル入力) でプロセスを開始します。", "INFO")
                self.audio_q = multiprocessing.Queue()
                self.vad_status_queue = multiprocessing.Queue(maxsize=1)

                self.audio_proc = multiprocessing.Process(target=file_audio_processor.file_audio_input_process, args=(self.audio_q, app_config, self.stop_event, self.app_log, self.vad_status_queue, self.audio_level_queue))
                self.model_proc = multiprocessing.Process(target=model_processor.model_processing_process, args=(self.audio_q, self.text_q, app_config, self.stop_event, self.app_log))
                
                self.audio_proc.start()
                self.model_proc.start()

        if app_config['tts_enabled']:
            self.app_log("TTSプロセスを開始します。", "INFO")
            self.tts_proc = multiprocessing.Process(
                target=tts_processor.tts_process,
                args=(self.tts_queue, app_config, self.stop_event, self.app_log)
            )
            self.tts_proc.start()
        
        return {
            "text_q": self.text_q,
            "vad_status_queue": self.vad_status_queue,
            "audio_level_queue": self.audio_level_queue,
            "tts_queue": self.tts_queue
        }, self.stop_event

    def stop_processes(self):
        """すべての実行中のプロセスを停止する。"""
        self.app_log("プロセス停止シグナル送信中...", "INFO")
        self.stop_event.set() # 全プロセスに停止シグナルを送る

        # 各プロセスが終了するのを待つ (タイムアウト付き)
        if self.audio_proc and self.audio_proc.is_alive():
            self.audio_proc.join(timeout=5)
            if self.audio_proc.is_alive():
                self.app_log("警告: オーディオ入力プロセスがタイムアウトしました。強制終了します。", "WARNING")
                self.audio_proc.terminate()
        if self.diarization_proc and self.diarization_proc.is_alive():
            self.diarization_proc.join(timeout=5)
            if self.diarization_proc.is_alive():
                self.app_log("警告: 話者分離プロセスがタイムアウトしました。強制終了します。", "WARNING")
                self.diarization_proc.terminate()
        if self.model_proc and self.model_proc.is_alive():
            self.model_proc.join(timeout=5)
            if self.model_proc.is_alive():
                self.app_log("警告: モデル処理プロセスがタイムアウトしました。強制終了します。", "WARNING")
                self.model_proc.terminate()
        if self.tts_proc and self.tts_proc.is_alive():
            self.tts_proc.join(timeout=5)
            if self.tts_proc.is_alive():
                self.app_log("警告: TTSプロセスがタイムアウトしました。強制終了します。", "WARNING")
                self.tts_proc.terminate()
        
        # すべてのキューを閉じる
        for q in [self.audio_q, self.audio_q_diarization, self.diarization_q_model, self.text_q, self.vad_status_queue, self.audio_level_queue, self.tts_queue]:
            if q:
                while not q.empty(): # キューに残っているデータを全て取り出す
                    try: q.get_nowait()
                    except queue.Empty: break
                q.close()
                q.join_thread() # キューのスレッドが終了するのを待つ

        # プロセスとキューの参照をリセット
        self.audio_q = None
        self.audio_q_diarization = None
        self.diarization_q_model = None
        self.text_q = None
        self.vad_status_queue = None
        self.audio_level_queue = None
        self.tts_queue = None
        self.audio_proc = None
        self.diarization_proc = None
        self.model_proc = None
        self.tts_proc = None

        self.app_log("プロセス停止完了。", "INFO")

    def are_processes_alive(self):
        """プロセスが生きているかどうかをチェックする。"""
        return (self.audio_proc and self.audio_proc.is_alive()) or \
               (self.diarization_proc and self.diarization_proc.is_alive()) or \
               (self.model_proc and self.model_proc.is_alive()) or \
               (self.tts_proc and self.tts_proc.is_alive())

    def get_queues(self):
        """現在のキューの辞書を返す。"""
        return {
            "text_q": self.text_q,
            "vad_status_queue": self.vad_status_queue,
            "audio_level_queue": self.audio_level_queue,
            "tts_queue": self.tts_queue
        }

    def get_stop_event(self):
        """ストップイベントを返す。"""
        return self.stop_event

