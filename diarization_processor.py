import multiprocessing
import queue
import time
import numpy as np
import traceback
import os
import torch
from pyannote.audio import Pipeline
from pyannote.core import Segment, Annotation
from datetime import datetime

# Hugging Faceアクセストークンを設定してください。
# 環境変数 HF_TOKEN に設定することを推奨します。
# 例: os.environ["HF_TOKEN"] = "hf_YOUR_ACTUAL_TOKEN_HERE"
# もしくは、直接ここに記述することも可能ですが、セキュリティ上非推奨です。
# HF_TOKEN = os.environ.get("HF_TOKEN", "") # この行はコメントアウトのまま、または削除

def diarization_processing_process(audio_input_queue, diarized_output_queue, config, stop_event, log_q_proc):
    """
    audio_input_queueから生の音声データを受け取り、話者分離を行い、
    話者情報付きの音声セグメントをdiarized_output_queueに送信する。
    Args:
        audio_input_queue (multiprocessing.Queue): 生の音声データを受け取るキュー。
        diarized_output_queue (multiprocessing.Queue): 話者情報付き音声セグメントを送信するキュー。
        config (dict): アプリケーション設定を含む辞書。
        stop_event (multiprocessing.Event): プロセス停止シグナルを受け取るためのイベント。
        log_q_proc (function): ログ出力用の関数。
    """
    sample_rate = config['sample_rate']
    frame_duration = config['frame_duration'] # ms

    # configからPyannoteモデル名を取得
    diarization_model_name = config.get('pyannote_model', "pyannote/speaker-diarization-3.1")
    
    # Hugging Faceトークンを環境変数から取得
    hf_token = os.environ.get("HF_TOKEN")
    if not hf_token:
        log_q_proc("[警告] 環境変数 HF_TOKEN が設定されていません。Pyannoteモデルのダウンロードに失敗する可能性があります。", "WARNING")
        log_q_proc("Hugging Faceのウェブサイトでアクセストークンを生成し、環境変数 HF_TOKEN に設定してください。", "WARNING")

    # Pyannote Pipelineのロード
    log_q_proc(f"Pyannoteモデル ({diarization_model_name}) をロード中...", "INFO")
    try:
        pipeline = Pipeline(diarization_model_name, use_auth_token=hf_token)
        
        # モデルを適切なデバイスに移動
        device = config['actual_device']
        if device == "cuda" and torch.cuda.is_available():
            pipeline.to(torch.device("cuda"))
            log_q_proc("PyannoteモデルをCUDAデバイスにロードしました。", "INFO")
        elif device == "xpu" and hasattr(torch, 'xpu') and torch.xpu.is_available(): # Intel GPU (XPU)
            pipeline.to(torch.device("xpu"))
            log_q_proc("PyannoteモデルをIntel XPUデバイスにロードしました。", "INFO")
        else:
            pipeline.to(torch.device("cpu"))
            log_q_proc("PyannoteモデルをCPUデバイスにロードしました。", "INFO")

        log_q_proc("Pyannoteモデルのロードが完了しました。", "INFO")
    except Exception as e:
        log_q_proc(f"[エラー] Pyannoteモデルのロードに失敗しました: {e}\n{traceback.format_exc()}", "ERROR")
        diarized_output_queue.put({"error": f"話者分離モデルのロード失敗: {e}"})
        return # モデルロード失敗時はプロセスを終了

    # 話者分離のためのバッファリング設定
    DIARIZATION_BUFFER_DURATION = 5 # seconds (Pyannoteが処理できる最小限の長さ)
    DIARIZATION_BUFFER_SIZE = int(DIARIZATION_BUFFER_DURATION * sample_rate * 2) # 2バイト/サンプル (int16)
    OVERLAP_SIZE = int(1 * sample_rate * 2) # 1秒のオーバーラップ (リアルタイム性を高めるため)

    audio_buffer = np.array([], dtype=np.int16)
    current_buffer_start_time = 0.0 # 現在のバッファの開始時刻 (秒)

    log_q_proc("話者分離処理プロセス開始。", "INFO")

    while not stop_event.is_set():
        try:
            # audio_input_queueから音声データを取得
            data = audio_input_queue.get(timeout=0.1)

            if data is None:
                break

            raw_audio_bytes = data["audio"]
            chunk_timestamp = data["timestamp"]

            p.frombuffer(raw_audio_bytes, dtype=np.int16)
            audio_buffer = np.concatenate((audio_buffer, new_audio_np))

            # 一定の長さのバッファが溜まったら話者分離を実行
            if len(audio_buffer) >= DIARIZATION_BUFFER_SIZE:
                # Pyannoteに渡す音声はfloat32形式が一般的
                audio_for_pyannote = audio_buffer.astype(np.float32) / 32768.0
                
                # Pyannoteのパイプラインに直接numpy配列を渡す
                diarization = pipeline({"waveform": torch.from_numpy(audio_for_pyannote).unsqueeze(0), "sample_rate": sample_rate})

                # 話者分離結果を処理
                for segment, track, label in diarization.itertracks(yield_label=True):
                    # セグメントの開始・終了時刻を元のオーディオストリームの絶対時刻に変換
                    segment_start_abs = current_buffer_start_time + segment.start
                    segment_end_abs = current_buffer_start_time + segment.end

                    # セグメントに対応する音声データを抽出
                    start_sample = int(segment.start * sample_rate)
                    end_sample = int(segment.end * sample_rate)
                    
                    # バッファの範囲内に収まるように調整
                    start_sample = max(0, start_sample)
                    end_sample = min(len(audio_buffer), end_sample)

                    if end_sample <= start_sample:
                        log_q_proc({"message": f"無効な音声セグメントが検出されました (話者: {label}, {segment.start:.2f}-{segment.end:.2f}s)。スキップします。", "level": "DEBUG"})
                        continue

                    segment_audio = audio_buffer[start_sample:end_sample]

                    # 音声セグメントが空でないことを確認
                    if segment_audio.size > 0:
                        # 話者情報付きでモデルプロセスに送信
                        if not diarized_output_queue.full():
                            diarized_output_queue.put({
                                "audio": segment_audio.tobytes(),
                                "speaker_id": label,
                                "start_time": segment_start_abs,
                                "end_time": segment_end_abs,
                                 "timestamp": data["timestamp"],

                            })
                        else:
                            log_q_proc({"message": "話者分離出力キューがフルです。セグメントをスキップしました。", "level": "WARNING"})
                    else:
                        log_q_proc({"message": f"空の音声セグメントが検出されました (話者: {label}, {segment.start:.2f}-{segment.end:.2f}s)。スキップします。", "level": "DEBUG"})

                # 処理したバッファをクリア (スライディングウィンドウ)
                audio_buffer = audio_buffer[DIARIZATION_BUFFER_SIZE - OVERLAP_SIZE:]
                current_buffer_start_time += (DIARIZATION_BUFFER_DURATION - (OVERLAP_SIZE / (sample_rate * 2)))

        except multiprocessing.queues.Empty:
            # キューが空の場合は少し待機
            time.sleep(0.01)
        except Exception as e:
            error_traceback = traceback.format_exc()
            log_q_proc({"message": f"[エラー] 話者分離処理中にエラーが発生しました: {e}\n{error_traceback}", "level": "ERROR"})
            diarized_output_queue.put({"error": f"話者分離エラー: {e}"}) # main_appにエラーを通知
            time.sleep(0.1) # エラー時のループを高速化しない

    log_q_proc("話者分離処理プロセスが終了しました。", "INFO")
    # 終了シグナルを送信
    try:
        diarized_output_queue.put(None)
    except Exception as e:
        log_q_proc(f"話者分離出力キューへの終了シグナル送信中にエラー: {e}", "ERROR")

