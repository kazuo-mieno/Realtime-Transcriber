import multiprocessing
from app_core import AppCore

if __name__ == "__main__":
    # Windowsでマルチプロセスを使用する場合に必要
    multiprocessing.freeze_support()
    
    # AppCoreのインスタンスを作成し、アプリケーションを実行
    app = AppCore()
    app.run()
