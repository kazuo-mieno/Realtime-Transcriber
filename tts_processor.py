import multiprocessing
import queue
import time
import traceback
import torch
from transformers import VitsModel, AutoTokenizer
import sounddevice as sd
import numpy as np

def tts_process(tts_queue, config, stop_event, log_q_proc):
    """
    TTSキューからテキストを受け取り、音声合成を行い、再生するプロセス。
    Args:
        tts_queue (multiprocessing.Queue): TTS用のテキストを受け取るキュー。
        config (dict): アプリケーション設定を含む辞書。
        stop_event (multiprocessing.Event): プロセス停止シグナルを受け取るためのイベント。
        log_q_proc (function): ログ出力用の関数。
    """
    log_q_proc("TTSプロセス開始。", "INFO")

    model_name = "vits-models/japanese" # 日本語VITSモデルの例
    
    device = config['actual_device']
    
    try:
        log_q_proc(f"TTSモデル ({model_name}) をロード中 (Device: {device})...", "INFO")
        model = VitsModel.from_pretrained(model_name)
        tokenizer = AutoTokenizer.from_pretrained(model_name)

        # モデルを適切なデバイスに移動
        if device == "cuda" and torch.cuda.is_available():
            model.to("cuda")
            log_q_proc("TTSモデルをCUDAデバイスにロードしました。", "INFO")
        elif device == "xpu" and hasattr(torch, 'xpu') and torch.xpu.is_available(): # Intel GPU (XPU)
            model.to("xpu")
            log_q_proc("TTSモデルをIntel XPUデバイスにロードしました。", "INFO")
        else:
            model.to("cpu")
            log_q_proc("TTSモデルをCPUデバイスにロードしました。", "INFO")
        
        log_q_proc("TTSモデルのロードが完了しました。", "INFO")

        while not stop_event.is_set():
            try:
                text_to_synthesize = tts_queue.get(timeout=0.1)
                
                if text_to_synthesize is None: # 終了シグナル
                    break

                log_q_proc(f"TTS: 「{text_to_synthesize[:30]}...」の音声を生成中", "DEBUG")
                
                # テキストをトークン化し、モデルに入力
                inputs = tokenizer(text_to_synthesize, return_tensors="pt").to(device)
                
                # 音声合成を実行
                with torch.no_grad():
                    audio_tensor = model(**inputs).waveform.squeeze(0).cpu().numpy()
                
                # 正規化 (float32からint16へ)
                audio_np_int16 = (audio_tensor * 32767).astype(np.int16)

                # 音声再生
                sd.play(audio_np_int16, model.config.sampling_rate)
                sd.wait() # 再生が完了するまで待機
                log_q_proc(f"TTS: 音声再生完了", "DEBUG")

            except queue.Empty:
                time.sleep(0.01) # キューが空の場合は少し待機
            except Exception as e:
                error_traceback = traceback.format_exc()
                log_q_proc(f"[エラー] TTS処理中にエラーが発生しました: {e}\n{error_traceback}", "ERROR")
                time.sleep(0.1) # エラー時のループを高速化しない

    except Exception as e:
        error_traceback = traceback.format_exc()
        log_q_proc(f"[致命的なエラー] TTSプロセス全体で未処理の例外が発生しました: {e}\n{error_traceback}", "ERROR")
    finally:
        log_q_proc("TTSプロセスが終了しました。", "INFO")
        # GPUメモリの最適化
        if device == "cuda" and torch.cuda.is_available():
            torch.cuda.empty_cache()
            log_q_proc({"message": "CUDAキャッシュをクリアしました。", "level": "DEBUG"})
        elif device == "xpu" and hasattr(torch, 'xpu') and torch.xpu.is_available():
            torch.xpu.empty_cache()
            log_q_proc({"message": "XPUキャッシュをクリアしました。", "level": "DEBUG"})

