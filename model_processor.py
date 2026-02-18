import numpy as np
from faster_whisper import WhisperModel
# 【修正】必要なHugging FaceのASR/翻訳コンポーネントをインポート
from transformers import M2M100ForConditionalGeneration, M2M100Tokenizer
from transformers import AutoProcessor, AutoModelForSpeechSeq2Seq 
import librosa # 【追加】Hugging Faceモデルのために音声ファイルを16kHzにリサンプリングするため
import noisereduce as nr
import time
from datetime import datetime
import multiprocessing
import traceback
import os
import torch

# Intel GPU (XPU) のための条件付きインポート
try:
    import intel_extension_for_pytorch as ipex
    _IPEX_AVAILABLE = True
except ImportError:
    _IPEX_AVAILABLE = False
    
# NOTE: 実際のアプリケーションでは、audio_data_bytesからWAVファイルを一時的に作成するロジックが必要です。
# 既存のコードが一時ファイルを作成していると仮定して、ここではそのファイルパス `temp_audio_file` を使用します。
# 一時ファイル作成ロジックがない場合は、`audio_processor.py` または `model_processor.py` のメインループ内で実装が必要です。
# ここでは、簡略化のため、`temp_audio_file` が適切に作成されているものと仮定して処理を進めます。

def model_processing_process(audio_queue, text_queue, config, stop_event, log_q_proc):
    """
    audio_queueから音声データを受け取り、ASRモデルで文字起こし、M2M100で翻訳し、
    結果をtext_queueに送信する。
    Args:
        audio_queue (multiprocessing.Queue): 音声データを受け取るキュー。
        text_queue (multiprocessing.Queue): 処理結果を送信するキュー。
        config (dict): アプリケーション設定を含む辞書。
        stop_event (multiprocessing.Event): プロセス停止シグナルを受け取るためのイベント。
        log_q_proc (function): ログ出力用の関数。
    """
    try:
        device = config['actual_device']
        model_selection = config['model_size'] # 選択されたASRモデル名
        source_lang_code = config['source_lang_code'] # 翻訳元言語コード
        
        # compute_type の設定をデバイスに応じて調整
        if device == "cuda":
            compute_type = "float16"
        elif device == "xpu": # Intel GPUの場合
            compute_type = "float16" 
        else: # cpuの場合
            compute_type = "float32"

        log_q_proc({"message": f"モデル処理プロセス開始 (Device: {device}, ASR: {model_selection}, M2M: {config['m2m_model_name']})", "level": "INFO"})
        
        # --- ASRモデルのロード ---
        whisper_model = None
        asr_model = None
        asr_processor = None
        asr_is_faster_whisper = False
        
        try:
            # 1. Faster Whisper モデルのロード (名前が "(高速化)" を含む場合)
            if "Whisper" in model_selection and "(高速化)" in model_selection:
                asr_is_faster_whisper = True
                # モデル名の形式を faster-whisper に合わせる (例: "large-v3 (高速化)" -> "large-v3")
                whisper_size = model_selection.split(' ')[0] 
                
                whisper_model_path = config.get('whisper_local_path')
                if whisper_model_path and os.path.exists(whisper_model_path):
                    whisper_model = WhisperModel(whisper_model_path, device=device, compute_type=compute_type)
                    log_q_proc({"message": f"Whisperモデルをローカルパス '{whisper_model_path}' からロードしました。", "level": "INFO"})
                else:
                    whisper_model = WhisperModel(whisper_size, device=device, compute_type=compute_type)
                    log_q_proc({"message": f"Faster Whisperモデル ({whisper_size}) をHugging Faceからロードしました。", "level": "INFO"})

            # 2. Hugging Face Transformers モデルのロード
            elif "rinna/nue-asr" in model_selection or "reazon-ai" in model_selection or "facebook/seamless-m4t-large" in model_selection:
                
                hf_repo_name = model_selection.split(' ')[0] 
                log_q_proc({"message": f"Hugging Face ASRモデル ({hf_repo_name}) をロード中...", "level": "INFO"})

                # compute_typeをtorch.dtypeに変換
                torch_dtype = torch.float16 if compute_type=="float16" else torch.float32

                asr_processor = AutoProcessor.from_pretrained(hf_repo_name)
                # モデルのロードとデバイスへの移動
                asr_model = AutoModelForSpeechSeq2Seq.from_pretrained(hf_repo_name, torch_dtype=torch_dtype).to(device)
                asr_model.eval()
                
                log_q_proc({"message": f"Hugging Face ASRモデル ({hf_repo_name}) のロードが完了しました。", "level": "INFO"})
            
            else:
                log_q_proc({"message": f"未対応のASRモデルが選択されました: {model_selection}。プロセスを終了します。", "level": "ERROR"})
                return

        except Exception as e:
            log_q_proc({"message": f"ASRモデル ({model_selection}) のロード中にエラーが発生しました: {e}\n{traceback.format_exc()}", "level": "ERROR"})
            return 

        # --- M2M100翻訳モデルのロード (既存のロジック) ---
        log_q_proc({"message": f"M2M100モデル ({config['m2m_model_name']}) をロード中...", "level": "INFO"})
        # M2M100のロードロジック (既存のまま)
        m2m_model = M2M100ForConditionalGeneration.from_pretrained(config['m2m_model_name'], torch_dtype=torch.float16 if device=="cuda" or device=="xpu" else torch.float32).to(device)
        m2m_tokenizer = M2M100Tokenizer.from_pretrained(config['m2m_model_name'])
        m2m_model.eval()
        log_q_proc({"message": "M2M100モデルのロードが完了しました。", "level": "INFO"})
        
        # --- メインループ ---
        while not stop_event.is_set():
            try:
                # 1. audio_queue から音声データを受信
                # ... (既存のキュー受信ロジックは省略)
                # audio_queue.get() は int16 のバイト列を返す（話者分離モードでは dict を返す）と仮定
                audio_data_bytes = audio_queue.get(timeout=0.01)

                # 2. データの整形とノイズリダクション
                # 話者分離モードの場合の処理を分岐
                if isinstance(audio_data_bytes, dict):
                    raw_audio_bytes = audio_data_bytes['audio']
                    speaker_id = audio_data_bytes.get("speaker_id", "不明")
                    start_time = audio_data_bytes.get("start_time")
                    end_time = audio_data_bytes.get("end_time")
                else:
                    raw_audio_bytes = audio_data_bytes
                    speaker_id = "不明"
                    start_time = None
                    end_time = None

                audio_array_int16 = np.frombuffer(raw_audio_bytes, dtype=np.int16)
                audio_array_float = audio_array_int16.astype(np.float32) / 32768.0

                if config['noise_suppression']:
                    audio_array_float = nr.reduce_noise(y=audio_array_float, sr=config['sample_rate'])
                
                # --- 一時ファイル書き出し ---
                # faster-whisperとlibrosa (HFモデル用) の両方がファイルパスを要求するため、WAVファイルとして書き出し
                temp_audio_file = os.path.join(os.getcwd(), f"temp_proc_{os.getpid()}_{time.time()}.wav")
                
                import wave
                with wave.open(temp_audio_file, 'wb') as wf:
                    wf.setnchannels(1) # モノラルを仮定
                    wf.setsampwidth(2) # 16bit = 2bytes
                    wf.setframerate(config['sample_rate'])
                    # ノイズリダクション後のfloatデータをint16に戻して書き込む
                    wf.writeframes((audio_array_float * 32767).astype(np.int16).tobytes())

                # ----------------------------------------------------
                # 4. 音声認識 (ASR) - ロジック分岐
                # ----------------------------------------------------
                transcribed_text = ""
                source_lang_detected = source_lang_code
                
                if asr_is_faster_whisper:
                    # 【Faster Whisperの実行】
                    segments, info = whisper_model.transcribe(
                        temp_audio_file, # <-- 一時ファイルパス
                        language=source_lang_code,
                        vad_filter=True, 
                        beam_size=config.get('whisper_beam_size', 5), 
                    )
                    transcribed_text = "".join([segment.text for segment in segments]).strip()
                    source_lang_detected = info.language # faster-whisperの言語検出を使用
                    
                else:
                    # 【Hugging Face Transformersの実行】
                    # librosaで音声ファイルをロードし、16kHzにリサンプリング
                    audio_input, _ = librosa.load(temp_audio_file, sr=16000) # 16kHzにリサンプリング

                    # モデル処理
                    inputs = asr_processor(audio_input, sampling_rate=16000, return_tensors="pt").to(device)
                    
                    forced_decoder_ids = None
                    hf_repo_name = model_selection.split(' ')[0] 

                    if hf_repo_name == "facebook/seamless-m4t-large":
                         forced_decoder_ids = asr_processor.get_decoder_prompt_ids(
                             language=source_lang_code, 
                             task="s2t" # Speech to Text のタスクを指定
                         )
                    elif source_lang_code != "auto":
                         # rinna/ReazonSpeechなどの一般的なSeq2Seqモデルの言語強制 (モデルによる)
                         try:
                             # Whisper系モデルと同じデコーダプロンプト形式が使えるモデル向け
                             forced_decoder_ids = asr_processor.get_decoder_prompt_ids(language=source_lang_code, task="transcribe")
                         except:
                             forced_decoder_ids = None

                    # 推論実行
                    with torch.no_grad():
                        generated_ids = asr_model.generate(
                            inputs["input_features"], 
                            forced_decoder_ids=forced_decoder_ids,
                            max_new_tokens=256 # 適宜調整
                        )
                    
                    transcribed_text = asr_processor.batch_decode(generated_ids, skip_special_tokens=True)[0].strip()
                    source_lang_detected = source_lang_code # HFモデルの言語検出は一旦スキップし、設定値を使用

                # --- テンポラリファイルのクリーンアップ ---
                if os.path.exists(temp_audio_file):
                    os.remove(temp_audio_file)

                # ----------------------------------------------------
                # 5. 翻訳 (Translation) - 既存のロジック
                # ----------------------------------------------------
                output_data = {
                    "source_text": transcribed_text,
                    "translations": {},
                    "source_lang": source_lang_detected,
                    "speaker_id": speaker_id, 
                    "start_time": start_time, 
                    "end_time": end_time
                }
                
                # ... (翻訳ロジックは既存のまま)

                # 翻訳ターゲット言語のループ
                for lang_key in ['lang1', 'lang2', 'lang3', 'lang4']:
                    lang_display_name = config[lang_key]
                    if lang_display_name != "翻訳しない" and source_lang_detected != "auto":
                        target_lang_code = config.get(f'{lang_key}_code')
                        
                        if target_lang_code and target_lang_code != source_lang_detected:
                            m2m_tokenizer.src_lang = source_lang_detected
                            
                            # 翻訳元テキストが空でないことを確認
                            if transcribed_text.strip():
                                encoded_source = m2m_tokenizer(transcribed_text, return_tensors="pt").to(device)
                                
                                with torch.no_grad():
                                    generated_tokens = m2m_model.generate(
                                        **encoded_source,
                                        forced_bos_token_id=m2m_tokenizer.get_lang_id(target_lang_code),
                                        max_length=256 # 適宜調整
                                    )
                                translated_text = m2m_tokenizer.batch_decode(generated_tokens, skip_special_tokens=True)[0].strip()
                                
                                output_data["translations"][lang_display_name] = translated_text
                            else:
                                output_data["translations"][lang_display_name] = ""
                        else:
                            log_q_proc({"message": f"翻訳元言語が不明なため、'{lang_display_name}' への翻訳をスキップしました。", "level": "WARNING"})

                # --- レイテンシの計算 ---
                if isinstance(audio_data_bytes, dict):
                    speech_end_ts = audio_data_bytes.get("speech_end_timestamp", time.perf_counter())
                    latency = time.perf_counter() - speech_end_ts
                else:
                    latency = 0

                # --- 【重要】ここを else の外に出します ---
                # これにより、どんな場合でもデータが完成し、送信されます
                output_data["timestamp"] = datetime.now().strftime("%H:%M:%S")
                output_data["latency"] = latency
                
                if "speaker_id" not in output_data or output_data["speaker_id"] is None:
                    output_data["speaker_id"] = "不明"

                print(f"[LATENCY] {latency:.3f} sec")
                
                # 最後に GUI へ送信
                text_queue.put(output_data)

                time.sleep(config['post_wait'])
                
            except multiprocessing.queues.Empty:
                time.sleep(0.01)
            except Exception as e:
                error_traceback = traceback.format_exc()
                log_q_proc({"message": f"[エラー] モデル処理中にエラーが発生しました: {e}\n{traceback.format_exc()}", "level": "ERROR"})
                text_queue.put({"error": f"モデル処理エラー: {e}"})
                time.sleep(config['post_wait'])
    except Exception as e:
        error_traceback = traceback.format_exc()
        log_q_proc({"message": f"[致命的なエラー] モデル処理プロセス全体で未処理の例外が発生しました: {e}\n{error_traceback}", "level": "ERROR"})
        text_queue.put({"error": f"致命的なモデル処理エラー: {e}"})
    finally:
        # GPUメモリの最適化
        if device == "cuda" and torch.cuda.is_available():
            torch.cuda.empty_cache()
            log_q_proc({"message": "CUDAキャッシュをクリアしました。", "level": "DEBUG"})
        elif device == "xpu" and _IPEX_AVAILABLE and torch.xpu.is_available():
             torch.xpu.empty_cache()
             log_q_proc({"message": "XPUキャッシュをクリアしました。", "level": "DEBUG"})
        log_q_proc({"message": "モデル処理プロセスが終了しました。", "level": "INFO"})