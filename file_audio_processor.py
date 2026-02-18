import soundfile as sf
import numpy as np
import webrtcvad
import time
import multiprocessing
import queue
import traceback
import os

def file_audio_input_process(audio_queue, config, stop_event, log_q_proc, vad_status_q_proc, audio_level_q_proc):
    """
    音声ファイルから音声データを読み込み、VADで音声区間を検出してaudio_queueに送信する。
    また、VADのステータスをvad_status_q_procに送信する。
    話者分離モードが有効な場合は、VADの検出結果に関わらず、連続的な音声フレームを送信する。
    さらに、リアルタイムの音声レベルをaudio_level_q_procに送信する。
    Args:
        audio_queue (multiprocessing.Queue): 処理された音声フレームを送信するためのキュー。
        config (dict): アプリケーション設定を含む辞書。
        stop_event (multiprocessing.Event): プロセス停止シグナルを受け取るためのイベント。
        log_q_proc (function): ログ出力用の関数。
        vad_status_q_proc (multiprocessing.Queue): VAD検出ステータスを送信するためのキュー。
        audio_level_q_proc (multiprocessing.Queue): 音声レベルを送信するためのキュー。
    """
    file_path = config['audio_file_path']
    target_sample_rate = config['sample_rate']
    frame_duration = config['frame_duration'] # メインのオーディオバッファのフレームデュレーション
    vad_mode = config['vad_mode']
    min_volume = config['min_volume']
    
    silent_limit_config = config['silent_limit']
    min_audio_buffer_len_config = config['min_audio_buffer_len']
    overlap_speech_mode_enabled = config.get('overlap_speech_mode_enabled', False)
    diarization_mode = config.get('diarization_mode', '無効')

    log_q_proc(f"ファイルからの音声入力プロセス開始 (ファイル: {os.path.basename(file_path)})", "INFO")

    # VADがサポートするサンプルレートとフレームデュレーション
    VAD_SUPPORTED_SAMPLE_RATES = [8000, 16000, 32000, 48000]
    VAD_SUB_FRAME_DURATION_MS = 10 # webrtcvadに渡すサブフレームのデュレーション (10ms, 20ms, 30msのいずれか)

    try:
        # soundfileで音声ファイルを読み込む
        # 読み込み時にリサンプリングも行う
        audio_file_data, samplerate_original = sf.read(file_path, dtype='int16')
        
        # 必要であればリサンプリング
        if samplerate_original != target_sample_rate:
            log_q_proc(f"音声ファイルを {samplerate_original}Hz から {target_sample_rate}Hz にリサンプリングします。", "INFO")
            num_samples_resampled = int(len(audio_file_data) * target_sample_rate / samplerate_original)
            audio_file_data = np.interp(
                np.arange(num_samples_resampled) * (samplerate_original / target_sample_rate),
                np.arange(len(audio_file_data)),
                audio_file_data
            ).astype(np.int16)
            samplerate_original = target_sample_rate # リサンプリング後のレートを更新

        if audio_file_data.ndim > 1:
            audio_file_data = audio_file_data.mean(axis=1).astype(np.int16) # ステレオをモノラルに変換

        # VAD初期化
        if vad_mode > 0:
            if target_sample_rate not in VAD_SUPPORTED_SAMPLE_RATES:
                log_q_proc(f"[エラー] webrtcvadはサンプルレート {target_sample_rate}Hz をサポートしていません。サポートされるレートは {VAD_SUPPORTED_SAMPLE_RATES} です。", "ERROR")
                stop_event.set() # エラーのためプロセスを停止
                return
            vad = webrtcvad.Vad(vad_mode)
        
        # メインのオーディオバッファのためのフレームサイズ (設定値に基づく)
        main_frame_size_samples = int(target_sample_rate * frame_duration / 1000)
        
        # VADに渡すサブフレームのサイズ (常に10ms)
        vad_sub_frame_size_samples = int(target_sample_rate * VAD_SUB_FRAME_DURATION_MS / 1000)
        vad_sub_frame_size_bytes = vad_sub_frame_size_samples * 2 # 16bit音声なので2倍

        log_q_proc(f"[DEBUG] Main frame duration: {frame_duration}ms ({main_frame_size_samples} samples)", "DEBUG")
        log_q_proc(f"[DEBUG] VAD sub-frame duration: {VAD_SUB_FRAME_DURATION_MS}ms ({vad_sub_frame_size_samples} samples, {vad_sub_frame_size_bytes} bytes)", "DEBUG")

        buffer = bytearray() # 音声データを一時的に保持するバッファ
        silent_chunks = 0 # 無音フレームのカウンタ

        # ファイルをメインのフレームサイズ単位で処理
        for i in range(0, len(audio_file_data), main_frame_size_samples):
            if stop_event.is_set():
                log_q_proc("停止イベントが設定されたため、ファイル処理を中断します。", "INFO")
                break

            current_frame_np = audio_file_data[i:i + main_frame_size_samples]
            
            # 最後のフレームが短い場合、VAD処理のためにパディングするかスキップ
            if len(current_frame_np) < main_frame_size_samples:
                log_q_proc(f"[DEBUG] Partial main frame detected. Actual len(current_frame_np): {len(current_frame_np)} (expected: {main_frame_size_samples}).", "DEBUG")
                current_frame_bytes = current_frame_np.tobytes()
                audio_buffer.extend(current_frame_bytes)
                break # ファイルの終端に達したためループを終了

            current_frame_bytes = current_frame_np.tobytes()

            # RMS (Root Mean Square) を計算して音量レベルを推定
            # 修正: np.maximum(0, ...) を追加して、負の値がnp.sqrtに渡されないようにする
            rms = np.sqrt(np.maximum(0, np.mean(current_frame_np**2)))
            normalized_rms = min(1.0, rms / 32767.0) # 0.0から1.0に正規化
            try:
                audio_level_q_proc.put_nowait(normalized_rms)
            except queue.Full:
                pass # キューがフルの場合はスキップ

            is_speech_this_chunk = False
            loud_this_chunk = False

            # VADが有効な場合のみVAD処理
            if vad_mode > 0:
                # current_frame_np を VAD用のサブフレームに分割して処理
                for j in range(0, len(current_frame_np), vad_sub_frame_size_samples):
                    sub_frame_np = current_frame_np[j:j + vad_sub_frame_size_samples]
                    
                    # サブフレームが期待されるVADフレームサイズと異なる場合はスキップ
                    if len(sub_frame_np) != vad_sub_frame_size_samples:
                        log_q_proc(f"[DEBUG] VADサブフレームが不正です (期待サンプル: {vad_sub_frame_size_samples}, 実際: {len(sub_frame_np)})。スキップします。", "DEBUG")
                        continue
                    
                    sub_frame_bytes = sub_frame_np.tobytes()
                    
                    try:
                        if vad.is_speech(sub_frame_bytes, target_sample_rate):
                            is_speech_this_chunk = True
                            break # 1つでも音声があればOK
                    except webrtcvad.Error as e:
                        log_q_proc(f"[ERROR] webrtcvad処理エラー: {e} (フレームバイト長: {len(sub_frame_bytes)}, サンプルレート: {target_sample_rate})", "ERROR")
                        is_speech_this_chunk = False # エラー時は音声なしと判断
                        break # このチャンクのVAD処理を中止

                loud_this_chunk = rms > min_volume # 音量による判定
                
                # VADステータスをGUIに送信
                try:
                    vad_status_q_proc.put_nowait(is_speech_this_chunk or loud_this_chunk)
                except queue.Full:
                    pass # キューがフルの場合はスキップ

            # 話者分離モードが有効な場合、VADに関わらず常にバッファリング
            if diarization_mode == "有効":
                buffer.extend(current_frame_bytes)
                # 話者分離プロセスに送信
                if len(buffer) >= target_sample_rate * min_audio_buffer_len_config * 2: # 2バイト/サンプル
                    if not audio_queue.full():
                        audio_queue.put(bytes(buffer))
                        buffer.clear()
                    else:
                        log_q_proc("オーディオキューがフルです。バッファをスキップしました。", "WARNING")
            else: # 通常のVADモード
                if vad_mode == 0: # VAD無効の場合、常にバッファリング
                    buffer.extend(current_frame_bytes)
                    if len(buffer) >= target_sample_rate * min_audio_buffer_len_config * 2:
                        if not audio_queue.full():
                            audio_queue.put(bytes(buffer))
                            buffer.clear()
                        else:
                            log_q_proc("オーディオキューがフルです。バッファをスキップしました。", "WARNING")
                else: # VAD有効の場合
                    if is_speech_this_chunk or loud_this_chunk:
                        buffer.extend(current_frame_bytes)
                        silent_chunks = 0
                    else:
                        silent_chunks += 1
                        if silent_chunks > silent_limit_config and buffer:
                            if len(buffer) >= target_sample_rate * min_audio_buffer_len_config * 2: # ここも修正
                                if not audio_queue.full():
                                    audio_queue.put(np.array(buffer, dtype=np.int16).tobytes()) # バイト列で送信
                                else:
                                    log_q_proc("オーディオキューがフルです。バッファをスキップしました。", "WARNING")
                            buffer.clear()
                            silent_chunks = 0 # バッファ送信後、無音カウンタをリセット
            
            time.sleep(frame_duration / 1000.0) # リアルタイムに近い速度で処理を進める

        # ファイルの最後まで処理が終わった後、残りのバッファを送信
        if buffer and not stop_event.is_set():
            if len(buffer) >= target_sample_rate * min_audio_buffer_len_config * 2:
                if not audio_queue.full():
                    audio_queue.put(np.array(buffer, dtype=np.int16).tobytes())
                else:
                    log_q_proc("オーディオキューがフルです。残りのバッファをスキップしました。", "WARNING")
            else:
                log_q_proc("バッファが最小長に満たないため、残りのバッファをスキップしました。", "INFO")
        
    except Exception as e:
        error_traceback = traceback.format_exc()
        log_q_proc(f"[エラー] ファイル音声入力プロセスでエラーが発生しました: {e}\n{error_traceback}", "ERROR")
    finally:
        log_q_proc("ファイル音声入力プロセスが終了しました。", "INFO")
        # 終了シグナルを送信 (モデルプロセスがキューからの入力を待機している場合)
        try:
            audio_queue.put(None)
        except Exception as e:
            log_q_proc(f"オーディオキューへの終了シグナル送信中にエラー: {e}", "ERROR")

