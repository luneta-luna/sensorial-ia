import os
import sys
import traceback
import sounddevice as sd
import queue
import json
from vosk import Model, KaldiRecognizer


try:
    import pyttsx3
except Exception:
    pyttsx3 = None
    _tts_engine = None
else:
    _tts_engine = None
    try:
        _tts_engine = pyttsx3.init()
        
        try:
            voices = _tts_engine.getProperty('voices')
        except Exception:
            voices = []
        chosen = None
        for v in voices:
            name_lower = (getattr(v, 'name', '') or '').lower()
            id_lower = (getattr(v, 'id', '') or '').lower()
         
            langs = ''
            try:
                langs = ''.join(getattr(v, 'languages', '') or []).lower()
            except Exception:
                langs = ''
            if 'pt' in name_lower or 'portugu' in name_lower or 'pt' in id_lower or 'pt-br' in id_lower or 'portuguese' in langs:
                chosen = getattr(v, 'id', None) or getattr(v, 'name', None)
                break
            
            if any(x in name_lower for x in ('maria', 'helena', 'daniela', 'paula', 'mariana')):
                chosen = getattr(v, 'id', None) or getattr(v, 'name', None)
                break
        if chosen:
            try:
                _tts_engine.setProperty('voice', chosen)
            except Exception:
               
                pass
      
        try:
            rate = _tts_engine.getProperty('rate')
            _tts_engine.setProperty('rate', int(rate * 0.9))
        except Exception:
            pass
        try:
            _tts_engine.setProperty('volume', 1.0)
        except Exception:
            pass
    except Exception as e:
        print("⚠️ Falha ao inicializar pyttsx3:", e)
        _tts_engine = None

def generate_local_response(text: str) -> str:
    """Gera uma resposta simples/local (rule-based) a partir do texto reconhecido.

    Essa função permite que o sistema responda sem depender de APIs externas.
    """
    t = (text or "").strip()
    if not t:
        return "Não entendi, pode repetir por favor?"
    lower = t.lower()
    
    if any(g in lower for g in ("oi", "olá", "ola", "bom dia", "boa tarde", "boa noite")):
        return "Olá! Estou aqui. Como posso ajudar?"
    if "seu nome" in lower or "como você se chama" in lower:
        return "Ainda não tenho um nome sofisticado, mas posso ajudar no que precisar."
    if "como você" in lower or "tudo bem" in lower:
        return "Estou bem, obrigado por perguntar!"
    if "horas" in lower or "que horas" in lower:
        from datetime import datetime
        return "Agora são " + datetime.now().strftime("%H:%M")
    # eco curto
    if len(t.split()) <= 5:
        return f"Você disse: {t}. Quer que eu faça algo com isso?"
    # resposta genérica
    return f"Entendi: {t}. Posso ajudar em mais alguma coisa?"


def speak_text(text: str) -> None:
    """Fala o texto localmente.

    Estratégia:
    1) Usa `pyttsx3` (engine inicializado uma vez) se disponível.
    2) Fallback para Windows SAPI via `pywin32` (win32com.client) se `pyttsx3` não estiver disponível ou falhar.
    3) Caso contrário, imprime a resposta e instruções de instalação.
    """
   
    if '_tts_engine' in globals() and globals().get('_tts_engine') is not None:
        try:
            globals()['_tts_engine'].say(text)
            globals()['_tts_engine'].runAndWait()
            return
        except Exception as e:
            print("⚠️ Erro no pyttsx3 durante a fala:", e)
            globals()['_tts_engine'] = None

   
    try:
        if globals().get('_sapi_voice') is None:
            import win32com.client
            globals()['_sapi_voice'] = win32com.client.Dispatch("SAPI.SpVoice")
        globals()['_sapi_voice'].Speak(text)
        return
    except Exception as e:
        
        print("🔈 (TTS não disponível localmente.)")
        print("Motivo:", e)
        print("Para habilitar TTS local, instale:")
        print("  pip install pyttsx3")
        print("Se houver erro 'cannot import name gen' instale:")
        print("  pip install comtypes==1.1.10")
        print("ou instale o fallback do Windows: pip install pywin32")
        print("Resposta (texto):", text)


base_model_dir = os.path.join("models", "vosk-model-small-pt-0.3")


if os.path.exists(os.path.join(base_model_dir, "models")):
    MODEL_PATH = os.path.join(base_model_dir, "models")
else:
    MODEL_PATH = base_model_dir

if not os.path.exists(MODEL_PATH):
    print("❌ Modelo não encontrado em:", os.path.abspath(MODEL_PATH))
    sys.exit(1)


print("🔍 Usando MODEL_PATH:", os.path.abspath(MODEL_PATH))
try:
    entries = os.listdir(MODEL_PATH)
    print("📂 Conteúdo da pasta do modelo:")
    for e in entries:
        print("  -", e)
except Exception:
    print("⚠️ Não foi possível listar o conteúdo da pasta do modelo:", MODEL_PATH)

print("🔄 Carregando modelo de voz...")
try:
    model = Model(MODEL_PATH)
    rec = KaldiRecognizer(model, 16000)
except Exception as exc:
    print("❌ Falha ao criar o modelo VOSK em:", os.path.abspath(MODEL_PATH))
    print("Exception:", str(exc))
    traceback.print_exc()
    print("Verifique se a pasta do modelo contém os arquivos do Kaldi (ex: final.mdl, Gr.fst, etc.) e se o pacote 'vosk' está corretamente instalado para sua plataforma.")
    sys.exit(1)

q = queue.Queue()
def callback(indata, frames, time, status):
    q.put(bytes(indata))

print("🎤 Fale algo (Ctrl+C para parar)...")

with sd.RawInputStream(samplerate=16000, blocksize=8000, dtype='int16',
                       channels=1, callback=callback):
    while True:
        data = q.get()
        if rec.AcceptWaveform(data):
            result = json.loads(rec.Result())
            if result.get("text"):
                recognized = result["text"]
                print("🗣️ Você disse:", recognized)
                response = generate_local_response(recognized)
                print("🤖 Resposta:", response)
                speak_text(response)