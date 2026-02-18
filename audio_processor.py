import sounddevice as sd
import numpy as np
import webrtcvad
import time
import multiprocessing
import queue
import traceback

def audio_input_process(audio_queue, config, stop_event, log_q_proc, vad_status_q_proc, audio_level_q_proc):
    """
    マイクから音声データを収集し、VADで音声区間を検出してaudio_queueに送信する。
    また、VADのステータスをvad_status_q_procに送信する。
    話者分離モードが有効な場合は、VADの検出結果に関わらず、連続的な音声フレームを送信する。
    さらに、リアルタイムの音声レベルをaudio_level_q_procに送信する。
    オーディオデバイスのエラー発生時には自動再接続を試みる。
    Args:
        audio_queue (multiprocessing.Queue): 処理された音声フレームを送信するためのキュー。
        config (dict): アプリケーション設定を含む辞書。
        stop_event (multiprocessing.Event): プロセス停止シグナルを受け取るためのイベント。
        log_q_proc (function): ログ出力用の関数。
        vad_status_q_proc (multiprocessing.Queue): VAD検出ステータスを送信するためのキュー。
        audio_level_q_proc (multiprocessing.Queue): 音声レベルを送信するためのキュー。
    """
    sample_rate = config['sample_rate']
    frame_duration = config['frame_duration'] # メインのオーディオバッファのフレームデュレーション
    vad_mode = config['vad_mode']
    min_volume = config['min_volume']
    
    silent_limit_config = config['silent_limit']
    min_audio_buffer_len_config = config['min_audio_buffer_len']
    overlap_speech_mode_enabled = config.get('overlap_speech_mode_enabled', False)
    diarization_mode = config.get('diarization_mode', '無効')

    audio_device_id_from_config = config['audio_device_id']

    max_reconnect_attempts = config.get('max_reconnect_attempts', 5)
    reconnect_cooldown_sec = config.get('reconnect_cooldown_sec', 3)

    # VADがサポートするサンプルレートとフレームデュレーション
    VAD_SUPPORTED_SAMPLE_RATES = [8000, 16000, 32000, 48000]
    VAD_SUB_FRAME_DURATION_MS = 10 # webrtcvadに渡すサブフレームのデュレーション (10ms, 20ms, 30msのいずれか)

    # VAD初期化
    if vad_mode > 0:
        if sample_rate not in VAD_SUPPORTED_SAMPLE_RATES:
            log_q_proc(f"[エラー] webrtcvadはサンプルレート {sample_rate}Hz をサポートしていません。サポートされるレートは {VAD_SUPPORTED_SAMPLE_RATES} です。", "ERROR")
            stop_event.set() # エラーのためプロセスを停止
            return
        vad = webrtcvad.Vad(vad_mode)
    
    # メインのオーディオバッファのためのフレームサイズ (設定値に基づく)
    main_frame_size_samples = int(sample_rate * frame_duration / 1000)
    
    # VADに渡すサブフレームのサイズ (常に10ms)
    vad_sub_frame_size_samples = int(sample_rate * VAD_SUB_FRAME_DURATION_MS / 1000)
    vad_sub_frame_size_bytes = vad_sub_frame_size_samples * 2 # 16bit音声なので2倍

    # オーディオバッファと無音カウンタを初期化
    audio_buffer = bytearray() # メインのオーディオキューに送るためのバッファ
    buffer_timestamp = None
    silent_chunks = 0 # 無音フレームのカウンタ
    
    log_q_proc("オーディオ入力プロセス開始。", "INFO")
    log_q_proc(f"[DEBUG] Main frame duration: {frame_duration}ms ({main_frame_size_samples} samples)", "DEBUG")
    log_q_proc(f"[DEBUG] VAD sub-frame duration: {VAD_SUB_FRAME_DURATION_MS}ms ({vad_sub_frame_size_samples} samples, {vad_sub_frame_size_bytes} bytes)", "DEBUG")


    reconnect_attempts = 0
    while not stop_event.is_set():
        try:
            # デバイスIDの決定
            audio_device_idx = None
            if audio_device_id_from_config != "デフォルト":
                try:
                    # "0: デバイス名" の形式からインデックスを抽出
                    audio_device_idx = int(audio_device_id_from_config.split(":")[0])
                except ValueError:
                    log_q_proc(f"無効なオーディオデバイスID形式: {audio_device_id_from_config}。デフォルトデバイスを使用します。", "WARNING")
                    audio_device_idx = None # デフォルトデバイスを使用
            
            # ストリームコールバック関数
            def callback(indata, frames, time_info, status):
                # nonlocal キーワードで外部スコープの変数を参照
                nonlocal silent_chunks, audio_buffer, buffer_timestamp

                if status:
                    log_q_proc(f"オーディオストリーム警告: {status}", "WARNING")
                
                # indataはNumPy配列 (samples, channels)
                # モノラルに変換 (channels=1なので不要なはずだが念のため)
                if indata.ndim > 1:
                    indata = indata.mean(axis=1).astype(np.int16)
                
                # RMS (Root Mean Square) を計算して音量レベルを推定
                # 修正: np.maximum(0, ...) を追加して、負の値がnp.sqrtに渡されないようにする
                rms = np.sqrt(np.maximum(0, np.mean(indata**2)))
                normalized_rms = min(1.0, rms / 32767.0) # 0.0から1.0に正規化
                try:
                    audio_level_q_proc.put_nowait(normalized_rms)
                except queue.Full:
                    pass # キューがフルの場合はスキップ

                # VAD処理のためのサブフレームに分割
                is_speech_this_chunk = False
                loud_this_chunk = False

                if vad_mode > 0:
                    for i in range(0, len(indata), vad_sub_frame_size_samples):
                        sub_frame_np = indata[i:i + vad_sub_frame_size_samples]
                        
                        # サブフレームが期待されるVADフレームサイズと異なる場合はスキップ
                        if len(sub_frame_np) != vad_sub_frame_size_samples:
                            log_q_proc(f"[DEBUG] VADサブフレームが不正です (期待サンプル: {vad_sub_frame_size_samples}, 実際: {len(sub_frame_np)})。スキップします。", "DEBUG")
                            continue
                        
                        sub_frame_bytes = sub_frame_np.tobytes()
                        
                        try:
                            if vad.is_speech(sub_frame_bytes, sample_rate):
                                is_speech_this_chunk = True
                                break # 1つでも音声があればOK
                        except webrtcvad.Error as e:
                            log_q_proc(f"[ERROR] webrtcvad処理エラー: {e} (フレームバイト長: {len(sub_frame_bytes)}, サンプルレート: {sample_rate})", "ERROR")
                            # エラーが発生した場合はVAD検出を無効にするか、処理をスキップ
                            is_speech_this_chunk = False # エラー時は音声なしと判断
                            break # このチャンクのVAD処理を中止

                    loud_this_chunk = rms > min_volume
                    
                    # VADステータスをGUIに送信
                    try:
                        vad_status_q_proc.put_nowait(is_speech_this_chunk or loud_this_chunk)
                    except queue.Full:
                        pass # キューがフルの場合はスキップ

                # メインのオーディオバッファにデータを追加
                current_frame_bytes = indata.tobytes() # コールバックで受け取った生のindata全体
                
                # 話者分離モードが有効な場合、VADに関わらず常にバッファリング
                # 話者分離モードが有効な場合、VADに関わらず常にバッファリング
                if diarization_mode == "有効":
                    audio_buffer.extend(current_frame_bytes)
                    # バッファが一定量溜まったら送信
                    if len(audio_buffer) >= sample_rate * min_audio_buffer_len_config * 2:
                        if not audio_queue.full():
                            # データを1つの辞書にまとめて、1回だけ送信する
                            data_to_send = {
                                "audio": bytes(audio_buffer),
                                "speech_end_timestamp": time.perf_counter()
                            }
                            audio_queue.put(data_to_send)
                            audio_buffer.clear()
                        else:
                            log_q_proc("オーディオキューがフルです。バッファをスキップしました。", "WARNING")
                else: # 通常のVADモード
                    if vad_mode == 0: # VAD無効の場合、常にバッファリング
                        if buffer_timestamp is None:
                            buffer_timestamp = time.perf_counter()
                        audio_buffer.extend(current_frame_bytes)
                        if len(audio_buffer) >= sample_rate * min_audio_buffer_len_config * 2:
                            if not audio_queue.full():
                                data_to_send = {
                                "audio": bytes(audio_buffer),
                                "speech_end_timestamp": time.perf_counter() # ここが計算の起点になります
                                }
                                audio_queue.put(data_to_send)


                                audio_buffer.clear()
                            else:
                                log_q_proc("オーディオキューがフルです。バッファをスキップしました。", "WARNING")
                    else: # VAD有効の場合
                        if is_speech_this_chunk or loud_this_chunk: # 音声または十分な音量がある場合
                            if buffer_timestamp is None:
                                buffer_timestamp = time.perf_counter()
                            audio_buffer.extend(current_frame_bytes)
                            silent_chunks = 0
                        else: # 無音の場合
                            silent_chunks += 1
                            if silent_chunks > silent_limit_config:
                                if len(audio_buffer) > 0:
                                    if len(audio_buffer) >= sample_rate * min_audio_buffer_len_config * 2:
                                        if not audio_queue.full():
                                            # 音声データとタイムスタンプをセットにする
                                            data_to_send = {
                                                "audio": bytes(audio_buffer),
                                                "speech_end_timestamp": time.perf_counter()
                                            }
                                            audio_queue.put(data_to_send)
                                        else:
                                            log_q_proc("オーディオキューがフルです。バッファをスキップしました。", "WARNING")
                                            audio_buffer.clear()
                                            silent_chunks = 0
                                        
                                    audio_buffer.clear()
                                silent_chunks = 0 # バッファ送信後、無音カウンタをリセット
                                
            with sd.InputStream(callback=callback, channels=1, samplerate=sample_rate, blocksize=main_frame_size_samples, dtype='int16', device=audio_device_idx):
                log_q_proc("オーディオストリームが正常に開始されました。", "INFO")
                reconnect_attempts = 0 # 正常開始でリセット
                while not stop_event.is_set():
                    time.sleep(0.01)
        except sd.PortAudioError as e:
            error_traceback = traceback.format_exc()
            log_q_proc(f"[エラー] PortAudioエラーが発生しました: {e}\n{error_traceback}", "ERROR")
            
            if reconnect_attempts < max_reconnect_attempts:
                reconnect_attempts += 1
                log_q_proc(f"オーディオストリームの再接続を試行中... ({reconnect_attempts}/{max_reconnect_attempts}回目)", "WARNING")
                time.sleep(reconnect_cooldown_sec)
            else:
                log_q_proc(f"オーディオストリームの再接続に失敗しました。最大試行回数 ({max_reconnect_attempts}) に達しました。", "ERROR")
                stop_event.set() # 再接続不能な場合はプロセスを停止
        except Exception as e:
            error_traceback = traceback.format_exc()
            log_q_proc(f"[エラー] オーディオ入力プロセスで予期せぬ致命的なエラーが発生しました: {e}\n{error_traceback}", "ERROR")
            stop_event.set() # 致命的なエラーの場合はプロセスを停止

    # プロセス終了時に残りのバッファを処理 (話者分離モードの場合のみ)
    if diarization_mode == "有効" and len(audio_buffer) > 0:
        if not audio_queue.full():
            audio_queue.put(bytes(audio_buffer))
        else:
            log_q_proc("オーディオキューがフルです。残りのバッファをスキップしました。", "WARNING")
    
    log_q_proc("オーディオ入力プロセスが終了しました。", "INFO")
    # 終了シグナルを送信 (モデルプロセスがキューからの入力を待機している場合)
    try:
        audio_queue.put(None)
    except Exception as e:
        log_q_proc(f"オーディオキューへの終了シグナル送信中にエラー: {e}", "ERROR")

