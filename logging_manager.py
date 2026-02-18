import logging
from datetime import datetime
import queue # queueモジュールをインポート

class LoggingManager:
    def __init__(self, log_queue, file_logger_name='application_log', log_file='application.log'):
        self.log_queue = log_queue
        self.file_logger = logging.getLogger(file_logger_name)
        self.file_logger.setLevel(logging.INFO)
        
        # ファイルハンドラを設定（既に存在しない場合のみ追加）
        if not any(isinstance(handler, logging.FileHandler) for handler in self.file_logger.handlers):
            log_file_handler = logging.FileHandler(log_file, encoding='utf-8')
            log_file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
            self.file_logger.addHandler(log_file_handler)

    def app_log(self, message, level="INFO"):
        """
        GUIのログ画面にメッセージを送信し、ファイルにも出力する関数。
        """
        if level == "INFO":
            self.file_logger.info(message)
        elif level == "WARNING":
            self.file_logger.warning(message)
        elif level == "ERROR":
            self.file_logger.error(message)
        elif level == "DEBUG":
            self.file_logger.debug(message)
        
        # GUIログキューにメッセージを送信
        if self.log_queue:
            if level != "DEBUG": # DEBUGレベルのログはGUIには表示しない
                try:
                    self.log_queue.put_nowait({"message": message, "level": level, "timestamp": datetime.now().strftime("%H:%M:%S")})
                except queue.Full:
                    # キューがフルの場合はログを破棄し、エラーログをファイルに出力
                    self.file_logger.warning("ログキューがフルです。GUIへのログメッセージをスキップしました。")
        else:
            # log_queueが設定されていない場合はコンソールに出力（テスト用など）
            print(f"[{datetime.now().strftime('%H:%M:%S')}] [{level}] {message}")

