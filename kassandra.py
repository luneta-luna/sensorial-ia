#!/usr/bin/env python3
# kassandra_tabs.py - VERSÃƒO COM PROBLEMA DA CÃ‚MERA CORRIGIDO

import os, sys, time, math, queue, json, threading, traceback
import subprocess
import shutil
import pickle
import webbrowser
import numpy as np
import requests
import re
import unicodedata
import re
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
try:
    import customtkinter as ctk
    CUSTOMTK_AVAILABLE = True
except Exception:
    ctk = None
    CUSTOMTK_AVAILABLE = False
from datetime import datetime
import hashlib
import sqlite3

# FunÃ§Ã£o para conectar ao banco de dados SQLite
def connect_db():
    db_path = os.path.join(SCRIPT_DIR, "kassandra.db")
    conn = sqlite3.connect(db_path)
    return conn

# FunÃ§Ã£o para criar tabela de usuÃ¡rios se nÃ£o existir
def create_users_table():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

# FunÃ§Ã£o para registrar usuÃ¡rio
def register_user(name, email, password):
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = connect_db()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)", (name, email, password_hash))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False  # Email jÃ¡ existe
    finally:
        conn.close()

# FunÃ§Ã£o para login
def login_user(email, password):
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM users WHERE email = ? AND password_hash = ?", (email, password_hash))
    user = cursor.fetchone()
    conn.close()
    return user[0] if user else None

# ImportaÃ§Ãµes opcionais com tratamento melhorado de erros


def ensure_face_column():
    """Garante coluna face_encoding na tabela users."""
    conn = connect_db()
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(users)")
        cols = [row[1] for row in cursor.fetchall()]
        if "face_encoding" not in cols:
            cursor.execute("ALTER TABLE users ADD COLUMN face_encoding BLOB")
            conn.commit()
    finally:
        conn.close()


def update_user_face(email, encoding):
    """Atualiza face_encoding do usuario pelo email."""
    conn = connect_db()
    try:
        cursor = conn.cursor()
        blob = sqlite3.Binary(pickle.dumps(encoding)) if encoding is not None else None
        cursor.execute("UPDATE users SET face_encoding = ? WHERE email = ?", (blob, email))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def get_users_with_face():
    """Retorna lista de (name, email, encoding_np) com face cadastrada."""
    conn = connect_db()
    users = []
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT name, email, face_encoding FROM users WHERE face_encoding IS NOT NULL")
        for name, email, blob in cursor.fetchall():
            try:
                encoding = pickle.loads(blob) if blob is not None else None
                if encoding is not None:
                    users.append((name, email, encoding))
            except Exception:
                continue
    finally:
        conn.close()
    return users


def delete_user_by_email(email: str) -> int:
    """Exclui usuario pelo email. Retorna numero de linhas removidas."""
    conn = connect_db()
    try:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE email = ?", (email,))
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def capture_face_encoding(timeout_seconds=None, samples=5, on_frame=None):
    """Captura encoding facial pelo webcam com face_recognition. Retorna np.array ou None."""
    if not dependencies.get('face_recognition'):
        return None
    if not dependencies.get('opencv'):
        return None

    cap = None
    try:
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW) if os.name == 'nt' else cv2.VideoCapture(0)
        if not cap.isOpened():
            return None
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass

        encodings = []
        start = time.time()
        if timeout_seconds is None:
            timeout_seconds = FACE_TIMEOUT
        while time.time() - start < timeout_seconds:
            ret, frame = cap.read()
            if not ret:
                time.sleep(0.05)
                continue

            # Preprocess para baixa iluminacao
            proc = frame
            try:
                lab = cv2.cvtColor(proc, cv2.COLOR_BGR2LAB)
                l, a, b = cv2.split(lab)
                clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                l2 = clahe.apply(l)
                lab = cv2.merge((l2, a, b))
                proc = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
            except Exception:
                pass

            rgb = cv2.cvtColor(proc, cv2.COLOR_BGR2RGB)
            # Detecta em resolucao menor para ficar leve
            small = cv2.resize(rgb, (0, 0), fx=0.5, fy=0.5)
            boxes_small = face_recognition.face_locations(small, model="hog", number_of_times_to_upsample=FACE_UPSAMPLE)
            boxes = []
            for (top, right, bottom, left) in boxes_small:
                boxes.append((top * 2, right * 2, bottom * 2, left * 2))
            if on_frame:
                try:
                    on_frame(frame, boxes)
                except Exception:
                    pass
            if len(boxes) != 1:
                time.sleep(0.05)
                continue

            # Filtra rosto pequeno (reduz falso positivo em baixa luz)
            (top, right, bottom, left) = boxes[0]
            face_area = max(1, (bottom - top) * (right - left))
            min_area = int((frame.shape[0] * frame.shape[1]) * 0.02)
            if face_area < min_area:
                time.sleep(0.05)
                continue

            enc = face_recognition.face_encodings(rgb, boxes, num_jitters=FACE_JITTERS, model="small")
            if enc:
                encodings.append(enc[0])
                if len(encodings) >= max(1, FACE_SAMPLES):
                    break

            time.sleep(0.05)

        if len(encodings) == 0:
            return None

        # Media dos embeddings para estabilizar
        return np.mean(encodings, axis=0)
    finally:
        if cap:
            cap.release()

dependencies = {
    'opencv': False,
    'mediapipe': False,
    'vosk': False,
    'sounddevice': False,
    'pyttsx3': False,
    'pyautogui': False,
    'PIL': False,
    'win32com': False,
    'face_recognition': False
}

try:
    import cv2
    from PIL import Image, ImageTk
    dependencies['opencv'] = True
    dependencies['PIL'] = True
    print("âœ“ OpenCV e PIL carregados")
except Exception as e:
    print(f"âœ— OpenCV/PIL nÃ£o disponÃ­veis: {e}")

try:
    import mediapipe as mp
    dependencies['mediapipe'] = True
    print("âœ“ MediaPipe carregado")
except Exception as e:
    print(f"âœ— MediaPipe nÃ£o disponÃ­vel: {e}")

try:
    import vosk
    from vosk import Model, KaldiRecognizer
    dependencies['vosk'] = True
    print("âœ“ VOSK carregado")
except Exception as e:
    print(f"âœ— VOSK nÃ£o disponÃ­vel: {e}")

try:
    import sounddevice as sd
    dependencies['sounddevice'] = True
    print("âœ“ SoundDevice carregado")
except Exception as e:
    print(f"âœ— SoundDevice nÃ£o disponÃ­vel: {e}")

try:
    import pyttsx3
    dependencies['pyttsx3'] = True
    print("âœ“ pyttsx3 carregado")
except Exception as e:
    print(f"âœ— pyttsx3 nÃ£o disponÃ­vel: {e}")

try:
    import pyautogui
    dependencies['pyautogui'] = True
    print("âœ“ PyAutoGUI carregado")
except Exception as e:
    print(f"âœ— PyAutoGUI nÃ£o disponÃ­vel: {e}")

try:
    import win32com.client
    dependencies['win32com'] = True
    print("âœ“ win32com carregado")
except Exception as e:
    print(f"âœ— win32com nÃ£o disponÃ­vel: {e}")

try:
    import face_recognition
    dependencies['face_recognition'] = True
    print("? face_recognition carregado")
except Exception as e:
    print(f"? face_recognition n?o dispon?vel: {e}")

# ---------------- CONFIG ----------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
VOSK_MODEL_FOLDER = os.path.join(SCRIPT_DIR, "models", "vosk-model-small-pt-0.3")
SAMPLE_RATE = 16000
FACE_UPSAMPLE = 1
FACE_SAMPLES = 6
FACE_MATCH_THRESHOLD = 0.6
FACE_TIMEOUT = 10
FACE_JITTERS = 1

# ---------------- STATE ----------------
class AppState:
    def __init__(self):
        # voice
        self.voice_running = False
        self.voice_continuous = False
        self.voice_thread = None
        self.vosk_model = None
        self.recognizer = None
        self._tts_engine = None
        self._sapi_voice = None
        self.voice_queue = queue.Queue()
        self.voice_stop = threading.Event()
        self.voice_request = threading.Event()
        self.voice_speaking_lock = threading.Lock()
        self.voice_speaking_count = 0

        # gestures
        self.gesture_running = False
        self.gesture_thread = None
        self.gesture_stop = threading.Event()
        self.gesture_to_voice = queue.Queue()

        # admin
        self.admin_logged_in = False

state = AppState()

def mark_voice_speaking(is_start: bool):
    """Marca estado global de fala para animaÃ§Ãµes da UI."""
    with state.voice_speaking_lock:
        if is_start:
            state.voice_speaking_count += 1
        else:
            state.voice_speaking_count = max(0, state.voice_speaking_count - 1)

def is_voice_speaking() -> bool:
    with state.voice_speaking_lock:
        return state.voice_speaking_count > 0

# ---------------- FUNÃ‡Ã•ES DE FALA (do kfala.py) ----------------
def generate_local_response(text: str) -> str:
    """Gera uma resposta simples/local (rule-based) a partir do texto reconhecido."""
    t = (text or "").strip()
    if not t:
        return "NÃ£o entendi, pode repetir por favor?"
    lower = t.lower()
    
    if any(g in lower for g in ("oi", "olÃ¡", "ola", "bom dia", "boa tarde", "boa noite")):
        return "OlÃ¡! Estou aqui. Como posso ajudar?"
    if "seu nome" in lower or "como vocÃª se chama" in lower:
        return "Ainda nÃ£o tenho um nome sofisticado, mas posso ajudar no que precisar."
    if "como vocÃª" in lower or "tudo bem" in lower:
        return "Estou bem, obrigado por perguntar!"
    if "horas" in lower or "que horas" in lower:
        return "Agora sÃ£o " + datetime.now().strftime("%H:%M")
    # eco curto
    if len(t.split()) <= 5:
        return f"VocÃª disse: {t}. Quer que eu faÃ§a algo com isso?"
    # resposta genÃ©rica
    return f"Entendi: {t}. Posso ajudar em mais alguma coisa?"

def open_google_chrome(url: str | None = None) -> bool:
    """Tenta abrir o Google Chrome localmente, opcionalmente com URL."""
    # Cache para abrir com menor latencia apos a primeira deteccao.
    if not hasattr(open_google_chrome, "_cached_exe"):
        open_google_chrome._cached_exe = None  # type: ignore[attr-defined]

    cached = open_google_chrome._cached_exe  # type: ignore[attr-defined]
    if cached and os.path.exists(cached):
        try:
            cmd = [cached]
            if url:
                cmd.append(url)
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except Exception:
            open_google_chrome._cached_exe = None  # type: ignore[attr-defined]

    candidates = [
        shutil.which("chrome"),
        shutil.which("chrome.exe"),
        os.path.join(os.environ.get("PROGRAMFILES", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
    ]

    for exe in candidates:
        if exe and os.path.exists(exe):
            try:
                cmd = [exe]
                if url:
                    cmd.append(url)
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                open_google_chrome._cached_exe = exe  # type: ignore[attr-defined]
                return True
            except Exception:
                continue

    if os.name == "nt":
        try:
            if url:
                subprocess.Popen(f'start chrome "{url}"', shell=True)
            else:
                subprocess.Popen("start chrome", shell=True)
            return True
        except Exception:
            pass

    if url:
        try:
            return bool(webbrowser.open(url))
        except Exception:
            return False
    return False

def handle_voice_action(text: str) -> str | None:
    """Executa comandos locais por voz e retorna resposta, se houver comando."""
    if not text:
        return None

    lower = normalize_text(text)
    compact = re.sub(r"\s+", " ", lower).strip()

    # Gatilho direto e curto: "abra google" / "abre google".
    google_cmd = (
        compact.startswith("abra google") or
        compact.startswith("abre google") or
        compact.startswith("abrir google") or
        compact.startswith("abra o google") or
        compact.startswith("abre o google") or
        compact.startswith("abrir o google") or
        compact.startswith("abra chrome") or
        compact.startswith("abre chrome") or
        compact.startswith("abrir chrome") or
        compact.startswith("abra o chrome") or
        compact.startswith("abre o chrome") or
        compact.startswith("abrir o chrome")
    )

    if google_cmd:
        if open_google_chrome("https://www.google.com"):
            return "Abrindo o Google."
        return "Nao consegui abrir o Google."

    # Comando direto: "abra o youtube" / "abre youtube".
    youtube_cmd = (
        compact.startswith("abra youtube") or
        compact.startswith("abre youtube") or
        compact.startswith("abrir youtube") or
        compact.startswith("abra o youtube") or
        compact.startswith("abre o youtube") or
        compact.startswith("abrir o youtube") or
        compact.startswith("abra you tube") or
        compact.startswith("abre you tube") or
        compact.startswith("abrir you tube")
    )
    if youtube_cmd:
        if open_google_chrome("https://www.youtube.com"):
            return "Abrindo o YouTube."
        return "Nao consegui abrir o YouTube."

    return None


def normalize_text(text: str) -> str:
    t = (text or "").strip().lower()
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return t


def should_use_web_answer(text: str) -> bool:
    q = (text or '').strip()
    nq = normalize_text(q)
    if not q:
        return False
    if '?' in q:
        return True
    if nq.startswith(('quem', 'o que', 'qual', 'quando', 'onde', 'por que', 'porque', 'como')):
        return True
    if len(nq.split()) >= 4 and not any(g in nq for g in ('oi', 'ola', 'bom dia', 'boa tarde', 'boa noite')):
        return True
    return False

def fetch_wiki_answer(question: str) -> str | None:
    """Busca resposta curta via Wikipedia (pt) usando API publica."""
    q = (question or "").strip()
    if not q:
        return None

    # Heuristica simples para remover prefixos comuns.
    nq = normalize_text(q)
    for prefix in ("quem foi", "quem e", "o que e", "o que foi", "qual e", "qual foi"):
        if nq.startswith(prefix):
            q = q[len(prefix):].strip()
            break

    if not q:
        return None
    q = re.sub(r"[\\?\\.!:,;]+$", "", q).strip()
    if not q:
        return None

    headers = {
        "User-Agent": "KassandraQt/1.0 (Wikipedia helper; contact: local-app)"
    }
    api_url = "https://pt.wikipedia.org/w/api.php"

    def _get_title_from_search(query_text: str) -> str | None:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query_text,
            "srlimit": 1,
            "utf8": 1,
            "format": "json"
        }
        r = requests.get(api_url, params=params, headers=headers, timeout=8)
        if r.status_code != 200:
            return None
        data = r.json()
        items = ((data or {}).get("query") or {}).get("search") or []
        if not items:
            return None
        return (items[0].get("title") or "").strip() or None

    def _get_extract_by_title(title: str) -> str | None:
        params = {
            "action": "query",
            "prop": "extracts",
            "titles": title,
            "exintro": 1,
            "explaintext": 1,
            "redirects": 1,
            "utf8": 1,
            "format": "json"
        }
        r = requests.get(api_url, params=params, headers=headers, timeout=8)
        if r.status_code != 200:
            return None
        data = r.json()
        pages = ((data or {}).get("query") or {}).get("pages") or {}
        for page in pages.values():
            extract = (page.get("extract") or "").strip()
            if extract:
                return extract
        return None

    try:
        title = _get_title_from_search(q)
        if not title:
            return None

        extract = _get_extract_by_title(title)
        if extract:
            return extract[:480]

        # Fallback extra: tenta resumo REST para casos sem extract no endpoint acima.
        rest_url = f"https://pt.wikipedia.org/api/rest_v1/page/summary/{title.replace(' ', '%20')}"
        rr = requests.get(rest_url, headers=headers, timeout=8)
        if rr.status_code != 200:
            return None
        page = rr.json()
        rest_extract = (page.get("extract") or "").strip()
        if not rest_extract:
            return None
        return rest_extract[:480]
    except Exception:
        return None

def init_tts():
    """Inicializa o sistema TTS igual ao kfala.py"""
    if not dependencies['pyttsx3']:
        return False
        
    if state._tts_engine is not None:
        return True
        
    try:
        state._tts_engine = pyttsx3.init()
        
        try:
            voices = state._tts_engine.getProperty('voices')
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
            if ('pt' in name_lower or 'portugu' in name_lower or 'brazil' in name_lower or
                'pt' in id_lower or 'pt-br' in id_lower or 'portuguese' in langs or 'brazil' in langs):
                chosen = getattr(v, 'id', None) or getattr(v, 'name', None)
                break
            
            if any(x in name_lower for x in ('maria', 'helena', 'daniela', 'paula', 'mariana')):
                chosen = getattr(v, 'id', None) or getattr(v, 'name', None)
                break
        if chosen:
            try:
                state._tts_engine.setProperty('voice', chosen)
            except Exception:
                pass
        else:
            # Sem voz PT encontrada: desativa pyttsx3 para forcar fallback SAPI
            state._tts_engine = None
            return False
      
        try:
            rate = state._tts_engine.getProperty('rate')
            state._tts_engine.setProperty('rate', int(rate * 0.9))
        except Exception:
            pass
        try:
            state._tts_engine.setProperty('volume', 1.0)
        except Exception:
            pass
        return True
    except Exception as e:
        print("âš ï¸ Falha ao inicializar pyttsx3:", e)
        state._tts_engine = None
        return False

def speak_text(text: str) -> None:
    """Fala o texto localmente - igual ao kfala.py"""
    mark_voice_speaking(True)
    try:
        # 1) Usa `pyttsx3` se disponivel
        if state._tts_engine is not None:
            try:
                state._tts_engine.say(text)
                state._tts_engine.runAndWait()
                return
            except Exception as e:
                print("?? Erro no pyttsx3 durante a fala:", e)
                state._tts_engine = None

        # 2) Fallback para Windows SAPI
        if dependencies['win32com']:
            try:
                if state._sapi_voice is None:
                    state._sapi_voice = win32com.client.Dispatch("SAPI.SpVoice")
                    # Preferir voz PT-BR no SAPI
                    try:
                        for v in state._sapi_voice.GetVoices():
                            vname = (v.GetDescription() or "").lower()
                            if "portugu" in vname or "brasil" in vname or "brazil" in vname:
                                state._sapi_voice.Voice = v
                                break
                    except Exception:
                        pass
                state._sapi_voice.Speak(text)
                return
            except Exception as e:
                print("? Erro SAPI:", e)

        # 3) Fallback final
        print(f"?? [TTS] {text}")
    finally:
        mark_voice_speaking(False)

def load_vosk_model():
    """Carrega o modelo VOSK igual ao kfala.py"""
    if not dependencies['vosk']:
        raise RuntimeError("VOSK nÃ£o estÃ¡ instalado")
        
    if state.vosk_model is not None:
        return True
        
    # Determinar caminho do modelo (igual ao kfala.py)
    base_model_dir = os.path.join("models", "vosk-model-small-pt-0.3")
    if os.path.exists(os.path.join(base_model_dir, "models")):
        MODEL_PATH = os.path.join(base_model_dir, "models")
    else:
        MODEL_PATH = base_model_dir

    if not os.path.exists(MODEL_PATH):
        raise FileNotFoundError(f"Modelo VOSK nÃ£o encontrado em: {MODEL_PATH}")

    print(f"ðŸ” Carregando modelo VOSK de: {os.path.abspath(MODEL_PATH)}")
    
    try:
        state.vosk_model = Model(MODEL_PATH)
        print("âœ… Modelo VOSK carregado com sucesso!")
        return True
    except Exception as e:
        raise RuntimeError(f"Falha ao carregar modelo VOSK: {e}")

def voice_thread_fn(ui_callback):
    """Thread para reconhecimento de voz - estilo kfala.py"""
    if not dependencies['sounddevice']:
        ui_callback("log", "âŒ sounddevice nÃ£o instalado")
        return
        
    try:
        load_vosk_model()
        ui_callback("log", "âœ… Modelo VOSK carregado - voz pronta!")
    except Exception as e:
        ui_callback("log", f"âŒ Erro VOSK: {e}")
        return

    # Inicializar TTS
    init_tts()
    
    # Configurar reconhecedor
    rec = KaldiRecognizer(state.vosk_model, SAMPLE_RATE)
    audio_queue = queue.Queue()
    
    def audio_callback(indata, frames, time_info, status):
        audio_queue.put(bytes(indata))

    ui_callback("log", "ðŸŽ¤ Sistema de voz pronto - aguardando comando...")

    try:
        with sd.RawInputStream(
            samplerate=SAMPLE_RATE, 
            blocksize=8000, 
            dtype='int16', 
            channels=1, 
            callback=audio_callback
        ):
            while not state.voice_stop.is_set() and state.voice_running:
                # Aguardar trigger manual ou de gestos
                triggered = state.voice_request.wait(timeout=0.5)
                
                # Verificar se hÃ¡ trigger de gestos
                try:
                    gesture_trigger = state.gesture_to_voice.get_nowait()
                    if gesture_trigger:
                        triggered = True
                except queue.Empty:
                    pass

                # Em modo continuo, escuta em loop sem precisar novo clique
                if not triggered and not state.voice_continuous:
                    continue

                if triggered:
                    state.voice_request.clear()
                ui_callback("log", "ðŸŽ¤ Gravando... Fale agora!")
                
                recognized_text = ""
                start_time = time.time()
                listen_seconds = 5  # tempo mÃ¡ximo de escuta
                
                while (time.time() - start_time < listen_seconds and 
                       not state.voice_stop.is_set()):
                    try:
                        data = audio_queue.get(timeout=0.5)
                    except queue.Empty:
                        continue
                        
                    if rec.AcceptWaveform(data):
                        result = json.loads(rec.Result())
                        recognized_text = result.get("text", "").strip()
                        if recognized_text:
                            break
                
                # Resultado final
                if not recognized_text:
                    final_result = json.loads(rec.FinalResult())
                    recognized_text = final_result.get("text", "").strip()

                if recognized_text:
                    ui_callback("log", f"âœ… Reconhecido: {recognized_text}")
                    ui_callback("recognized", recognized_text)
                    action_response = handle_voice_action(recognized_text)
                    if action_response:
                        response = action_response
                    elif should_use_web_answer(recognized_text):
                        wiki_answer = fetch_wiki_answer(recognized_text)
                        response = wiki_answer if wiki_answer else generate_local_response(recognized_text)
                    else:
                        response = generate_local_response(recognized_text)
                    ui_callback("response", response)
                    ui_callback("log", f"ðŸ¤– Resposta: {response}")
                    threading.Thread(target=speak_text, args=(response,), daemon=True).start()
                else:
                    # Evita spam de TTS quando escuta contÃ­nua estÃ¡ ativa
                    if state.voice_continuous:
                        ui_callback("log", "â€¦ Sem fala detectada, continuando escuta contÃ­nua.")
                    else:
                        ui_callback("log", "âŒ Nada reconhecido")
                        threading.Thread(target=speak_text, args=("NÃ£o ouvi nada, repita por favor.",), daemon=True).start()
                    
    except Exception as e:
        ui_callback("log", f"âŒ Erro captura Ã¡udio: {e}")

# ---------------- FUNÃ‡Ã•ES DE GESTOS (do knavegator.py) ----------------
class GestureController:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        # Config mais estavel: tracking continuo + uma mao para reduzir jitter/latencia
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=1,
            model_complexity=1,
            min_detection_confidence=0.65,
            min_tracking_confidence=0.6
        )
        self.mp_draw = mp.solutions.drawing_utils

        # Configuracoes da tela e mouse
        self.screen_width, self.screen_height = pyautogui.size() if dependencies['pyautogui'] else (800, 600)
        self.prev_x, self.prev_y = 0, 0
        if dependencies['pyautogui']:
            pyautogui.FAILSAFE = False

        # Controle de gestos
        self.scroll_mode = False
        self.drag_mode = False
        self.last_pinch = False

        # Tunables de suavizacao e deteccao
        self.smoothing_min_alpha = 0.32
        self.smoothing_max_alpha = 0.82
        self.deadzone_px = 2
        self.scroll_sensitivity = 7

        # Histerese para reduzir falso positivo de pinca
        self.pinch_threshold_down = 0.045
        self.pinch_threshold_up = 0.065

        # Cooldowns separados para evitar disparos repetidos
        now = time.time()
        self.last_screenshot_time = now
        self.last_scroll_toggle_time = now
        self.screenshot_cooldown = 1.2
        self.scroll_toggle_cooldown = 0.8

    def calculate_distance(self, p1, p2):
        """Calcula distancia entre dois pontos normalizados."""
        return math.sqrt((p1.x - p2.x) ** 2 + (p1.y - p2.y) ** 2)

    def _smooth_pointer(self, mouse_x, mouse_y):
        # Suavizacao adaptativa: rapido em movimento grande, estavel em micro-jitter.
        dx = mouse_x - self.prev_x
        dy = mouse_y - self.prev_y
        speed = math.sqrt(dx * dx + dy * dy)
        norm = min(speed / 80.0, 1.0)
        alpha = self.smoothing_min_alpha + (self.smoothing_max_alpha - self.smoothing_min_alpha) * norm

        smooth_x = int(self.prev_x + alpha * dx)
        smooth_y = int(self.prev_y + alpha * dy)

        if abs(smooth_x - self.prev_x) <= self.deadzone_px:
            smooth_x = self.prev_x
        if abs(smooth_y - self.prev_y) <= self.deadzone_px:
            smooth_y = self.prev_y

        return smooth_x, smooth_y

    def detect_gestures(self, frame, ui_callback):
        # Espelhar primeiro e processar esse mesmo frame para manter coordenadas consistentes.
        frame = cv2.flip(frame, 1)
        frame_height, frame_width, _ = frame.shape
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(frame_rgb)

        if results.multi_hand_landmarks:
            hand_landmarks = results.multi_hand_landmarks[0]

            self.mp_draw.draw_landmarks(
                frame,
                hand_landmarks,
                self.mp_hands.HAND_CONNECTIONS
            )

            # Pontos importantes da mao
            thumb_tip = hand_landmarks.landmark[4]
            index_tip = hand_landmarks.landmark[8]
            middle_tip = hand_landmarks.landmark[12]
            ring_tip = hand_landmarks.landmark[16]
            pinky_tip = hand_landmarks.landmark[20]

            index_pip = hand_landmarks.landmark[6]
            middle_pip = hand_landmarks.landmark[10]
            ring_pip = hand_landmarks.landmark[14]
            pinky_pip = hand_landmarks.landmark[18]
            wrist = hand_landmarks.landmark[0]

            # Controle do mouse (dado indicador)
            mouse_x = int(index_tip.x * self.screen_width)
            mouse_y = int(index_tip.y * self.screen_height)
            smooth_x, smooth_y = self._smooth_pointer(mouse_x, mouse_y)

            # Gestos
            pinch_dist = self.calculate_distance(thumb_tip, index_tip)
            if self.last_pinch:
                pinch = pinch_dist < self.pinch_threshold_up
            else:
                pinch = pinch_dist < self.pinch_threshold_down

            index_up = index_tip.y < index_pip.y
            middle_up = middle_tip.y < middle_pip.y
            ring_down = ring_tip.y > ring_pip.y
            pinky_down = pinky_tip.y > pinky_pip.y
            peace = index_up and middle_up and ring_down and pinky_down and abs(index_tip.x - middle_tip.x) > 0.05

            fist = all(
                finger.y > wrist.y
                for finger in [index_tip, middle_tip, ring_tip, pinky_tip]
            )

            now = time.time()

            # Pinca: clique/arrasto + trigger de voz
            if pinch and not self.last_pinch:
                ui_callback("log", "?? Pinca detectada - acionando voz...")
                try:
                    state.gesture_to_voice.put_nowait("pinch")
                except Exception:
                    pass

                if not self.drag_mode and dependencies['pyautogui']:
                    pyautogui.mouseDown()
                    self.drag_mode = True

            elif not pinch and self.last_pinch:
                if self.drag_mode and dependencies['pyautogui']:
                    pyautogui.mouseUp()
                    self.drag_mode = False
                elif dependencies['pyautogui']:
                    pyautogui.click()

            # Paz: screenshot (cooldown dedicado)
            if peace and dependencies['pyautogui'] and (now - self.last_screenshot_time) > self.screenshot_cooldown:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"screenshot_{timestamp}.png"
                pyautogui.screenshot(filename)
                ui_callback("log", f"?? Screenshot salvo: {filename}")
                self.last_screenshot_time = now

            # Punho fechado: toggle scroll (cooldown dedicado)
            if fist and (now - self.last_scroll_toggle_time) > self.scroll_toggle_cooldown:
                self.scroll_mode = not self.scroll_mode
                ui_callback("log", f"?? Modo scroll: {'ON' if self.scroll_mode else 'OFF'}")
                self.last_scroll_toggle_time = now

            # Atualiza estado do mouse
            if self.scroll_mode and dependencies['pyautogui']:
                scroll_amount = int((self.prev_y - smooth_y) / self.scroll_sensitivity)
                if abs(scroll_amount) > 0:
                    pyautogui.scroll(scroll_amount)
                cv2.putText(frame, "Modo Scroll", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
            elif dependencies['pyautogui']:
                pyautogui.moveTo(smooth_x, smooth_y, duration=0)

            # Feedback visual
            cv2.circle(
                frame,
                (int(index_tip.x * frame_width), int(index_tip.y * frame_height)),
                10,
                (0, 255, 0),
                -1
            )

            if self.drag_mode:
                cv2.putText(frame, "Arrastando", (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 0, 0), 2)

            self.prev_x, self.prev_y = smooth_x, smooth_y
            self.last_pinch = pinch

        return frame

def gestures_thread_fn(ui_callback):
    """Thread para reconhecimento de gestos."""
    if not dependencies['opencv']:
        ui_callback("log", "? OpenCV nao instalado")
        return

    if not dependencies['mediapipe']:
        ui_callback("log", "? MediaPipe nao instalado")
        return

    cap = None
    camera_index = 0

    # Tenta indices comuns com backend estavel no Windows
    for i in range(3):
        try:
            if os.name == 'nt':
                cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            else:
                cap = cv2.VideoCapture(i)

            if cap.isOpened():
                ret, test_frame = cap.read()
                if ret and test_frame is not None:
                    camera_index = i
                    ui_callback("log", f"? Camera {i} encontrada e funcionando")
                    break
                cap.release()
                cap = None
            else:
                if cap:
                    cap.release()
                cap = None
        except Exception as e:
            ui_callback("log", f"? Erro ao acessar camera {i}: {e}")
            if cap:
                cap.release()
            cap = None

    if cap is None or not cap.isOpened():
        ui_callback("log", "? Nao foi possivel abrir nenhuma camera")
        try:
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                ui_callback("log", "? Camera indisponivel apos todas as tentativas")
                return
        except Exception as e:
            ui_callback("log", f"? Erro final ao acessar camera: {e}")
            return

    # Ajustes para reduzir latencia
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)
    try:
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    except Exception:
        pass

    actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    actual_fps = cap.get(cv2.CAP_PROP_FPS)

    ui_callback("log", f"?? Camera {camera_index}: {actual_width}x{actual_height} ({actual_fps:.1f} FPS)")

    controller = GestureController()
    ui_callback("log", "? Sistema de gestos iniciado")
    ui_callback("log", "?? Dedo indicador: Move o cursor")
    ui_callback("log", "?? Pinca: Clique + Ativa voz")
    ui_callback("log", "?? Paz: Screenshot")
    ui_callback("log", "? Punho: Alternar modo scroll")

    frame_count = 0
    last_log_time = time.time()

    try:
        while not state.gesture_stop.is_set() and state.gesture_running:
            ret, frame = cap.read()
            if not ret:
                ui_callback("log", "? Erro ao ler frame da camera")
                time.sleep(0.02)
                continue

            try:
                processed_frame = controller.detect_gestures(frame, ui_callback)
            except Exception as e:
                ui_callback("log", f"? Erro ao processar gestos: {e}")
                processed_frame = frame

            frame_count += 1
            try:
                display_frame = cv2.resize(processed_frame, (640, 480))
                img_rgb = cv2.cvtColor(display_frame, cv2.COLOR_BGR2RGB)
                pil_image = Image.fromarray(img_rgb)
                photo_image = ImageTk.PhotoImage(image=pil_image)
                ui_callback("video", photo_image)
            except Exception:
                pass

            current_time = time.time()
            if current_time - last_log_time > 5:
                ui_callback("log", f"?? Sistema de gestos rodando... ({frame_count / 5:.1f} FPS)")
                frame_count = 0
                last_log_time = current_time

            # Menor pausa para reduzir lag de movimento
            time.sleep(0.005)

    except Exception as e:
        ui_callback("log", f"? Erro na thread de gestos: {e}")
        traceback.print_exc()
    finally:
        if cap:
            cap.release()
        ui_callback("video", None)
        ui_callback("log", "?? Sistema de gestos finalizado")

# ---------------- UI APP ----------------
AppBase = ctk.CTk if CUSTOMTK_AVAILABLE else tk.Tk

class KassandraTabsApp(AppBase):
    def __init__(self):
        super().__init__()
        self.title("Kassandra - Fala e Gestos")
        self.geometry("1120x760")
        self.minsize(980, 680)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._setup_theme()
        self._ui_queue = queue.Queue()
        self.after(100, self._process_ui_queue)

        create_users_table()  # Criar tabela ao iniciar
        ensure_face_column()
        self._build_ui()
        self._apply_ui_polish()
        self._show_dependency_status()

    def _setup_theme(self):
        """Configura tema base da interface."""
        self.colors = {
            "bg": "#f3f5f7",
            "text": "#1f2937",
            "muted": "#6b7280",
            "card": "#ffffff",
            "primary": "#0f766e",
            "primary_dark": "#115e59",
            "danger": "#b91c1c",
            "danger_dark": "#991b1b",
            "info": "#1d4ed8",
            "info_dark": "#1e40af",
            "ok_bg": "#e8f7ef",
            "stop_bg": "#fee2e2"
        }
        if CUSTOMTK_AVAILABLE:
            ctk.set_appearance_mode("light")
            ctk.set_default_color_theme("green")
            try:
                self.configure(fg_color=self.colors["bg"])
            except Exception:
                self.configure(bg=self.colors["bg"])
        else:
            self.configure(bg=self.colors["bg"])
            style = ttk.Style(self)
            try:
                style.theme_use("clam")
            except Exception:
                pass
            style.configure("TNotebook", background=self.colors["bg"], borderwidth=0)
            style.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 10, "bold"))

    def _style_action_button(self, btn, variant="primary"):
        palette = {
            "primary": (self.colors["primary"], self.colors["primary_dark"]),
            "danger": (self.colors["danger"], self.colors["danger_dark"]),
            "info": (self.colors["info"], self.colors["info_dark"])
        }
        bg, active = palette.get(variant, palette["primary"])
        if CUSTOMTK_AVAILABLE and ctk is not None and isinstance(btn, ctk.CTkButton):
            btn.configure(
                fg_color=bg,
                hover_color=active,
                text_color="white",
                corner_radius=8,
                font=("Segoe UI", 12, "bold")
            )
        else:
            btn.configure(
                bg=bg,
                fg="white",
                activebackground=active,
                activeforeground="white",
                relief="flat",
                bd=0,
                padx=12,
                pady=6,
                cursor="hand2"
            )

    def _apply_ui_polish(self):
        """Aplica ajustes visuais sem alterar a logica funcional."""
        if CUSTOMTK_AVAILABLE:
            try:
                self.configure(fg_color=self.colors["bg"])
            except Exception:
                pass
        else:
            self.configure(bg=self.colors["bg"])

        def apply_base_colors(widget):
            for child in widget.winfo_children():
                is_ctk_widget = (
                    CUSTOMTK_AVAILABLE and
                    child.__class__.__module__.startswith("customtkinter")
                )

                if is_ctk_widget:
                    # CTk widgets nao aceitam argumentos Tk como bg/fg.
                    try:
                        child.configure(fg_color=self.colors["bg"])
                    except Exception:
                        pass
                    try:
                        child.configure(text_color=self.colors["text"])
                    except Exception:
                        pass
                    apply_base_colors(child)
                    continue

                if isinstance(child, tk.Frame):
                    child.configure(bg=self.colors["bg"])
                elif isinstance(child, tk.Label):
                    bg = child.cget("bg")
                    if bg not in ("black", "#000000"):
                        child.configure(bg=self.colors["bg"], fg=self.colors["text"])
                elif isinstance(child, tk.Entry):
                    child.configure(
                        relief="flat",
                        bg=self.colors["card"],
                        fg=self.colors["text"],
                        insertbackground=self.colors["text"],
                        highlightthickness=1,
                        highlightbackground="#d9dde3"
                    )
                elif isinstance(child, tk.Button):
                    text_btn = (child.cget("text") or "").lower()
                    variant = "primary"
                    if "parar" in text_btn:
                        variant = "danger"
                    elif "ouvir" in text_btn or "ativar" in text_btn or "login" in text_btn:
                        variant = "info"
                    self._style_action_button(child, variant)
                apply_base_colors(child)

        apply_base_colors(self)

        # Ajuste de botoes principais
        if hasattr(self, "fala_start_btn"):
            self._style_action_button(self.fala_start_btn, "primary")
        if hasattr(self, "fala_stop_btn"):
            self._style_action_button(self.fala_stop_btn, "danger")
        if hasattr(self, "fala_listen_btn"):
            self._style_action_button(self.fala_listen_btn, "info")
        if hasattr(self, "gestos_start_btn"):
            self._style_action_button(self.gestos_start_btn, "primary")
        if hasattr(self, "gestos_stop_btn"):
            self._style_action_button(self.gestos_stop_btn, "danger")
        if hasattr(self, "gestos_voice_btn"):
            self._style_action_button(self.gestos_voice_btn, "info")
        if hasattr(self, "btn_register"):
            self._style_action_button(self.btn_register, "primary")
        if hasattr(self, "btn_login"):
            self._style_action_button(self.btn_login, "info")
        if hasattr(self, "btn_register_face"):
            self._style_action_button(self.btn_register_face, "primary")
        if hasattr(self, "btn_login_face"):
            self._style_action_button(self.btn_login_face, "info")
        if hasattr(self, "btn_admin_login"):
            self._style_action_button(self.btn_admin_login, "danger")
        if hasattr(self, "btn_ver_usuarios"):
            self._style_action_button(self.btn_ver_usuarios, "info")
        if hasattr(self, "btn_delete_user"):
            self._style_action_button(self.btn_delete_user, "danger")

        # Areas de destaque
        if hasattr(self, "recognized_label"):
            try:
                self.recognized_label.configure(fg_color="#eef6ff", text_color=self.colors["text"])
            except Exception:
                self.recognized_label.configure(bg="#eef6ff", fg=self.colors["text"], relief="flat")
        if hasattr(self, "response_label"):
            try:
                self.response_label.configure(fg_color="#ebfaf1", text_color=self.colors["text"])
            except Exception:
                self.response_label.configure(bg="#ebfaf1", fg=self.colors["text"], relief="flat")
        if hasattr(self, "fala_log"):
            self.fala_log.configure(
                bg=self.colors["card"],
                fg=self.colors["text"],
                insertbackground=self.colors["text"],
                relief="flat",
                highlightthickness=1,
                highlightbackground="#d9dde3"
            )

        if hasattr(self, "gestos_status"):
            try:
                self.gestos_status.configure(fg_color=self.colors["stop_bg"], text_color=self.colors["text"])
            except Exception:
                self.gestos_status.configure(bg=self.colors["stop_bg"], fg=self.colors["text"], relief="flat")

    def _show_dependency_status(self):
        """Mostrar status das dependÃªncias"""
        status_lines = ["Status das DependÃªncias:"]
        for dep, available in dependencies.items():
            status = "âœ…" if available else "âŒ"
            status_lines.append(f"  {status} {dep}")
        
        full_status = "\n".join(status_lines)
        print(full_status)
        self._append_system_log(full_status)

    def _set_status_text(self, widget, text, color):
        try:
            widget.configure(text=text, text_color=color)
        except Exception:
            widget.config(text=text, fg=color)

    def _set_gestos_status(self, text, bg_color):
        try:
            self.gestos_status.configure(text=text, fg_color=bg_color, text_color=self.colors["text"])
        except Exception:
            self.gestos_status.config(text=text, bg=bg_color, fg=self.colors["text"])

    def _build_ui(self):
        if CUSTOMTK_AVAILABLE:
            self.tabview = ctk.CTkTabview(
                self,
                fg_color=self.colors["bg"],
                segmented_button_selected_color=self.colors["primary"],
                segmented_button_selected_hover_color=self.colors["primary_dark"]
            )
            self.tabview.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

            tab_fala = self.tabview.add("Fala")
            tab_gestos = self.tabview.add("Gestos")
            tab_cadastro = self.tabview.add("Cadastro/Login")
            tab_admin = self.tabview.add("Admin")
        else:
            nb = ttk.Notebook(self)
            nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

            tab_fala = ttk.Frame(nb)
            nb.add(tab_fala, text="Fala")

            tab_gestos = ttk.Frame(nb)
            nb.add(tab_gestos, text="Gestos")

            tab_cadastro = ttk.Frame(nb)
            nb.add(tab_cadastro, text="Cadastro/Login")

            tab_admin = ttk.Frame(nb)
            nb.add(tab_admin, text="Admin")

        self._build_tab_fala(tab_fala)
        self._build_tab_gestos(tab_gestos)
        self._build_tab_cadastro(tab_cadastro)
        self._build_tab_admin(tab_admin)

    def _build_tab_fala(self, parent):
        """Aba de Fala com avatar dominante e controles sempre visiveis."""
        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(
                parent,
                text="Sistema de Fala (VOSK + TTS)",
                font=("Segoe UI", 20, "bold"),
                text_color=self.colors["text"]
            ).pack(anchor="w", pady=(10, 6), padx=8)
            frame = ctk.CTkFrame(parent, fg_color="transparent")
        else:
            tk.Label(parent, text="Sistema de Fala (VOSK + TTS)", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=6)
            frame = tk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        # Linha de controle sempre visivel
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=(2, 8))

        if CUSTOMTK_AVAILABLE:
            self.fala_start_btn = ctk.CTkButton(btn_frame, text="Iniciar Fala", command=self._start_fala)
            self.fala_stop_btn = ctk.CTkButton(btn_frame, text="Parar Fala", command=self._stop_fala)
            self.fala_listen_btn = ctk.CTkButton(btn_frame, text="Ouvir Agora", command=self._listen_now)
        else:
            self.fala_start_btn = tk.Button(btn_frame, text="Iniciar Fala", command=self._start_fala)
            self.fala_stop_btn = tk.Button(btn_frame, text="Parar Fala", command=self._stop_fala)
            self.fala_listen_btn = tk.Button(btn_frame, text="Ouvir Agora", command=self._listen_now)

        self.fala_start_btn.pack(side=tk.LEFT, padx=4)
        self.fala_stop_btn.pack(side=tk.LEFT, padx=4)
        self.fala_listen_btn.pack(side=tk.LEFT, padx=4)

        # Avatar ocupa a maior parte da aba
        avatar_frame = ctk.CTkFrame(frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(frame)
        avatar_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        self.face_canvas = tk.Canvas(
            avatar_frame,
            bg="#0b1220",
            highlightthickness=0,
            bd=0
        )
        self.face_canvas.pack(fill=tk.BOTH, expand=True)
        self.face_canvas.bind("<Configure>", lambda _e: self._draw_talking_face(4, "Modo: Ocioso", "#cbd5e1"))
        self._init_talking_face()

        # Resumos de reconhecimento/resposta no rodape
        results_frame = ctk.CTkFrame(frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(frame)
        results_frame.pack(fill=tk.X, expand=False, pady=(0, 6))

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(results_frame, text="Texto Reconhecido", font=("Segoe UI", 13, "bold"), text_color=self.colors["text"]).pack(anchor="w")
            self.recognized_label = ctk.CTkLabel(
                results_frame,
                text="-",
                anchor="w",
                justify="left",
                wraplength=980,
                fg_color="#eef6ff",
                text_color=self.colors["text"],
                corner_radius=8,
                height=34
            )
        else:
            tk.Label(results_frame, text="Texto Reconhecido:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
            self.recognized_label = tk.Label(results_frame, text="-", anchor="w", justify="left", bg="#f0f8ff", relief="solid", borderwidth=1, wraplength=980, height=2)
        self.recognized_label.pack(fill=tk.X, pady=(3, 6), ipady=2)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(results_frame, text="Resposta", font=("Segoe UI", 13, "bold"), text_color=self.colors["text"]).pack(anchor="w")
            self.response_label = ctk.CTkLabel(
                results_frame,
                text="-",
                anchor="w",
                justify="left",
                wraplength=980,
                fg_color="#ebfaf1",
                text_color=self.colors["text"],
                corner_radius=8,
                height=42
            )
        else:
            tk.Label(results_frame, text="Resposta:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
            self.response_label = tk.Label(results_frame, text="-", anchor="w", justify="left", bg="#f0fff0", relief="solid", borderwidth=1, wraplength=980, height=2)
        self.response_label.pack(fill=tk.X, pady=(3, 6), ipady=3)

        # Log compacto no fim
        log_frame = ctk.CTkFrame(frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(frame)
        log_frame.pack(fill=tk.X, expand=False)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(log_frame, text="Log do Sistema", font=("Segoe UI", 12, "bold"), text_color=self.colors["text"]).pack(anchor="w")
        else:
            tk.Label(log_frame, text="Log do Sistema:", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        self.fala_log = scrolledtext.ScrolledText(log_frame, height=4, wrap=tk.WORD)
        self.fala_log.pack(fill=tk.X, expand=False, pady=4)
        self.fala_log.insert("1.0", "Clique em Iniciar Fala e depois em Ouvir Agora para iniciar.\n")
        self.fala_log.config(state=tk.DISABLED)

    def _init_talking_face(self):
        """Inicializa avatar pseudo-3D e loop de animacao."""
        if not hasattr(self, "face_canvas"):
            return

        self._face_anim_phase = 0.0
        self._scanline_phase = 0.0
        self._draw_talking_face(4, "Modo: Ocioso", "#cbd5e1")
        self._animate_talking_face()

    def _draw_talking_face(self, mouth_open, status_text, status_color):
        if not hasattr(self, "face_canvas"):
            return

        c = self.face_canvas
        c.delete("all")

        w = max(c.winfo_width(), 480)
        h = max(c.winfo_height(), 260)
        cx = w / 2
        cy = h * 0.50
        r = min(w, h) * 0.34

        bg = "#1a1670"
        grid = "#2a3a8f"
        wire = "#d9dcff"
        glow = "#aab6ff"

        # Fundo com grade estilo wireframe
        c.create_rectangle(0, 0, w, h, fill=bg, outline="")
        step = max(18, int(min(w, h) * 0.04))
        for x in range(0, int(w), step):
            c.create_line(x, 0, x, h, fill=grid, width=1)
        for y in range(0, int(h), step):
            c.create_line(0, y, w, y, fill=grid, width=1)

        # Scanline vertical suave para dar efeito dinamico
        scan_x = int((self._scanline_phase % 1.0) * w)
        c.create_line(scan_x, 0, scan_x, h, fill=glow, width=2)
        c.create_line(scan_x - 3, 0, scan_x - 3, h, fill=glow, width=1)
        c.create_line(scan_x + 3, 0, scan_x + 3, h, fill=glow, width=1)

        # Contorno principal da cabeca
        c.create_oval(cx - r * 0.82, cy - r, cx + r * 0.82, cy + r, outline=wire, width=2)

        # Linhas verticais (meridianos)
        for p in (-0.68, -0.5, -0.32, -0.16, 0.0, 0.16, 0.32, 0.5, 0.68):
            c.create_oval(
                cx - r * (0.82 - abs(p) * 0.18),
                cy - r,
                cx + r * (0.82 - abs(p) * 0.18),
                cy + r,
                outline=wire,
                width=1
            )

        # Linhas horizontais (paralelos)
        for p in (-0.72, -0.52, -0.34, -0.18, 0.0, 0.2, 0.4, 0.6, 0.78):
            ry = r * (1.0 - abs(p) * 0.35)
            y = cy + p * r
            c.create_oval(
                cx - r * 0.82,
                y - ry * 0.08,
                cx + r * 0.82,
                y + ry * 0.08,
                outline=wire,
                width=1
            )

        # Olhos wireframe
        eye_y = cy - r * 0.18
        eye_rx = r * 0.18
        eye_ry = r * 0.09
        lx = cx - r * 0.28
        rx = cx + r * 0.28
        c.create_oval(lx - eye_rx, eye_y - eye_ry, lx + eye_rx, eye_y + eye_ry, outline=wire, width=2)
        c.create_oval(rx - eye_rx, eye_y - eye_ry, rx + eye_rx, eye_y + eye_ry, outline=wire, width=2)

        # Nariz wireframe
        c.create_line(cx, cy - r * 0.05, cx - r * 0.08, cy + r * 0.22, fill=wire, width=2)
        c.create_line(cx, cy - r * 0.05, cx + r * 0.08, cy + r * 0.22, fill=wire, width=2)
        c.create_line(cx - r * 0.08, cy + r * 0.22, cx + r * 0.08, cy + r * 0.22, fill=wire, width=2)

        # Boca wireframe animada
        mouth_w = r * 0.50
        mouth_h = max(5, mouth_open)
        mouth_y = cy + r * 0.40
        c.create_oval(
            cx - mouth_w / 2,
            mouth_y - mouth_h / 2,
            cx + mouth_w / 2,
            mouth_y + mouth_h / 2,
            outline=wire,
            width=2
        )
        c.create_line(cx - mouth_w * 0.45, mouth_y, cx + mouth_w * 0.45, mouth_y, fill=wire, width=1)

        c.create_text(cx, h - 18, text=status_text, fill=status_color, font=("Segoe UI", 11, "bold"))

    def _animate_talking_face(self):
        if not hasattr(self, "face_canvas") or not self.winfo_exists():
            return

        self._face_anim_phase += 0.45
        self._scanline_phase += 0.01
        speaking = is_voice_speaking()

        if speaking:
            mouth_open = 9 + int(abs(math.sin(self._face_anim_phase)) * 24)
            status_text = "Modo: Falando"
            status_color = "#86efac"
        else:
            mouth_open = 5
            status_text = "Modo: Ocioso"
            status_color = "#cbd5e1"

        self._draw_talking_face(mouth_open, status_text, status_color)
        self.after(70, self._animate_talking_face)

    def _build_tab_gestos(self, parent):
        """Aba de Gestos - interface em CTk com fallback Tk."""
        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(parent, text="Controle por Gestos (MediaPipe)", font=("Segoe UI", 20, "bold"), text_color=self.colors["text"]).pack(anchor="w", pady=(10, 6), padx=8)
            main_frame = ctk.CTkFrame(parent, fg_color="transparent")
        else:
            tk.Label(parent, text="Controle por Gestos (MediaPipe)", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=6)
            main_frame = tk.Frame(parent)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        left_frame = ctk.CTkFrame(main_frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(left_frame, text="Visualizacao da Camera", font=("Segoe UI", 14, "bold"), text_color=self.colors["text"]).pack(anchor="w")
            video_container = ctk.CTkFrame(left_frame, fg_color=self.colors["card"], corner_radius=10)
        else:
            tk.Label(left_frame, text="Visualizacao da Camera:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
            video_container = tk.Frame(left_frame, relief="solid", borderwidth=2)
        video_container.pack(pady=6, fill=tk.BOTH, expand=True)

        self.gestos_video_label = tk.Label(
            video_container,
            bg="black",
            text="Camera nao iniciada\nClique em Iniciar Gestos",
            fg="white",
            font=("Segoe UI", 12),
            width=80,
            height=30
        )
        self.gestos_video_label.pack(padx=2, pady=2, fill=tk.BOTH, expand=True)

        right_frame = ctk.CTkFrame(main_frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(main_frame)
        right_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=8)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(right_frame, text="Controles", font=("Segoe UI", 14, "bold"), text_color=self.colors["text"]).pack(anchor="w")
            control_frame = ctk.CTkFrame(right_frame, fg_color="transparent")
        else:
            tk.Label(right_frame, text="Controles:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
            control_frame = tk.Frame(right_frame)
        control_frame.pack(fill=tk.X, pady=8)

        if CUSTOMTK_AVAILABLE:
            self.gestos_start_btn = ctk.CTkButton(control_frame, text="Iniciar Gestos", command=self._start_gestos, width=170)
            self.gestos_stop_btn = ctk.CTkButton(control_frame, text="Parar Gestos", command=self._stop_gestos, width=170)
            self.gestos_voice_btn = ctk.CTkButton(control_frame, text="Ativar Voz", command=self._gestos_trigger_voice, width=170)
        else:
            self.gestos_start_btn = tk.Button(control_frame, text="Iniciar Gestos", command=self._start_gestos, width=15)
            self.gestos_stop_btn = tk.Button(control_frame, text="Parar Gestos", command=self._stop_gestos, width=15)
            self.gestos_voice_btn = tk.Button(control_frame, text="Ativar Voz", command=self._gestos_trigger_voice, width=15)
        self.gestos_start_btn.pack(fill=tk.X, pady=4)
        self.gestos_stop_btn.pack(fill=tk.X, pady=4)
        self.gestos_voice_btn.pack(fill=tk.X, pady=4)

        status_frame = ctk.CTkFrame(right_frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(right_frame)
        status_frame.pack(fill=tk.X, pady=12)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(status_frame, text="Status", font=("Segoe UI", 14, "bold"), text_color=self.colors["text"]).pack(anchor="w")
            self.gestos_status = ctk.CTkLabel(status_frame, text="Parado", fg_color=self.colors["stop_bg"], text_color=self.colors["text"], corner_radius=8, width=170)
        else:
            tk.Label(status_frame, text="Status:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
            self.gestos_status = tk.Label(status_frame, text="Parado", font=("Segoe UI", 9), bg="#ffe6e6", relief="solid", borderwidth=1, width=15)
        self.gestos_status.pack(fill=tk.X, pady=4, ipady=2)

        help_frame = ctk.CTkFrame(right_frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(right_frame)
        help_frame.pack(fill=tk.X, pady=8)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(help_frame, text="Instrucoes", font=("Segoe UI", 14, "bold"), text_color=self.colors["text"]).pack(anchor="w")
        else:
            tk.Label(help_frame, text="Instrucoes:", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        instructions = tk.Text(help_frame, height=12, width=25, font=("Segoe UI", 8), wrap=tk.WORD, bg="#f9f9f9")
        instructions.pack(fill=tk.BOTH, pady=4)
        instructions.insert("1.0",
            "Dedo Indicador:\n"
            "  - Move o cursor do mouse\n\n"
            "Pinca (Polegar+Indicador):\n"
            "  - Clique do mouse\n"
            "  - Ativa reconhecimento de voz\n\n"
            "Sinal de Paz:\n"
            "  - Tira screenshot\n\n"
            "Punho Fechado:\n"
            "  - Alterna modo scroll\n\n"
            "Dica: mantenha a mao estavel e com boa iluminacao"
        )
        instructions.config(state=tk.DISABLED)

    def _build_tab_cadastro(self, parent):
        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(parent, text="Cadastro e Login de Usuarios", font=("Segoe UI", 20, "bold"), text_color=self.colors["text"]).pack(anchor="w", pady=(10, 6), padx=8)
            frame = ctk.CTkFrame(parent, fg_color="transparent")
        else:
            tk.Label(parent, text="Cadastro e Login de Usuarios", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=6)
            frame = tk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(frame, text="Nome", text_color=self.colors["text"]).pack(anchor="w")
            self.name_entry = ctk.CTkEntry(frame)
            ctk.CTkLabel(frame, text="Email", text_color=self.colors["text"]).pack(anchor="w")
            self.email_entry = ctk.CTkEntry(frame)
            ctk.CTkLabel(frame, text="Senha", text_color=self.colors["text"]).pack(anchor="w")
            self.password_entry = ctk.CTkEntry(frame, show="*")
        else:
            tk.Label(frame, text="Nome:").pack(anchor="w")
            self.name_entry = tk.Entry(frame)
            tk.Label(frame, text="Email:").pack(anchor="w")
            self.email_entry = tk.Entry(frame)
            tk.Label(frame, text="Senha:").pack(anchor="w")
            self.password_entry = tk.Entry(frame, show="*")

        self.name_entry.pack(fill=tk.X, pady=2)
        self.email_entry.pack(fill=tk.X, pady=2)
        self.password_entry.pack(fill=tk.X, pady=2)

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=8)

        if CUSTOMTK_AVAILABLE:
            self.btn_register = ctk.CTkButton(btn_frame, text="Cadastrar", command=self._user_register, width=140)
            self.btn_login = ctk.CTkButton(btn_frame, text="Login", command=self._user_login, width=140)
            self.btn_register_face = ctk.CTkButton(btn_frame, text="Cadastrar com Face", command=self._user_register_face, width=180)
            self.btn_login_face = ctk.CTkButton(btn_frame, text="Login com Face", command=self._user_login_face, width=180)
        else:
            self.btn_register = tk.Button(btn_frame, text="Cadastrar", command=self._user_register)
            self.btn_login = tk.Button(btn_frame, text="Login", command=self._user_login)
            self.btn_register_face = tk.Button(btn_frame, text="Cadastrar com Face", command=self._user_register_face)
            self.btn_login_face = tk.Button(btn_frame, text="Login com Face", command=self._user_login_face)
        self.btn_register.pack(side=tk.LEFT, padx=4)
        self.btn_login.pack(side=tk.LEFT, padx=4)
        self.btn_register_face.pack(side=tk.LEFT, padx=4)
        self.btn_login_face.pack(side=tk.LEFT, padx=4)

        if CUSTOMTK_AVAILABLE:
            self.cadastro_status = ctk.CTkLabel(frame, text="", text_color=self.colors["info"])
        else:
            self.cadastro_status = tk.Label(frame, text="", fg="blue")
        self.cadastro_status.pack(pady=8)

    def _user_register(self):
        name = self.name_entry.get().strip()
        email = self.email_entry.get().strip()
        password = self.password_entry.get().strip()
        if not name or not email or not password:
            self._set_status_text(self.cadastro_status, "Preencha todos os campos.", "red")
            return
        if register_user(name, email, password):
            self._set_status_text(self.cadastro_status, "UsuÃ¡rio cadastrado com sucesso!", "green")
        else:
            self._set_status_text(self.cadastro_status, "Email jÃ¡ cadastrado.", "red")

    def _user_login(self):
        email = self.email_entry.get().strip()
        password = self.password_entry.get().strip()
        user_name = login_user(email, password)
        if user_name:
            self._set_status_text(self.cadastro_status, f"Bem-vindo, {user_name}!", "green")
            threading.Thread(
                target=speak_text,
                args=(f"Ol?, estou ao seu dispor {user_name}.",),
                daemon=True
            ).start()
            # Aqui vocÃª pode desbloquear outras abas ou funcionalidades
        else:
            self._set_status_text(self.cadastro_status, "Email ou senha incorretos.", "red")
    def _set_status_text_async(self, widget, text, color):
        self.after(0, lambda: self._set_status_text(widget, text, color))

    def _open_face_scan_window(self, title):
        if getattr(self, "face_scan_window", None) is not None:
            try:
                self.face_scan_window.destroy()
            except Exception:
                pass
        self.face_scan_window = tk.Toplevel(self)
        self.face_scan_window.title(title)
        self.face_scan_window.geometry("520x420")
        self.face_scan_window.resizable(False, False)
        self.face_scan_label = tk.Label(self.face_scan_window, text="Inicializando camera...")
        self.face_scan_label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    def _close_face_scan_window(self):
        if getattr(self, "face_scan_window", None) is None:
            return
        try:
            self.face_scan_window.destroy()
        except Exception:
            pass
        self.face_scan_window = None
        self.face_scan_label = None

    def _update_face_scan_frame(self, frame, boxes):
        # Executa no thread da UI
        if getattr(self, "face_scan_label", None) is None:
            return
        frame_draw = frame.copy()
        for (top, right, bottom, left) in boxes:
            cv2.rectangle(frame_draw, (left, top), (right, bottom), (0, 255, 0), 2)
        display = cv2.resize(frame_draw, (480, 360))
        rgb = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(rgb)
        photo = ImageTk.PhotoImage(image=pil_image)
        self.face_scan_label.configure(image=photo, text="")
        self.face_scan_label.image = photo

    def _user_register_face(self):
        name = self.name_entry.get().strip()
        email = self.email_entry.get().strip()
        password = self.password_entry.get().strip()
        if not name or not email or not password:
            self._set_status_text(self.cadastro_status, "Preencha todos os campos.", "red")
            return
        if not dependencies.get('face_recognition') or not dependencies.get('opencv'):
            self._set_status_text(self.cadastro_status, "Face_recognition ou OpenCV nao instalado.", "red")
            return

        def worker():
            self._set_status_text_async(self.cadastro_status, "Olhe para a camera para cadastrar o rosto...", "blue")
            self.after(0, lambda: self._open_face_scan_window("Cadastro Facial"))
            def on_frame(frame, boxes):
                self.after(0, lambda f=frame, b=boxes: self._update_face_scan_frame(f, b))
            enc = capture_face_encoding(on_frame=on_frame)
            self.after(0, self._close_face_scan_window)
            if enc is None:
                self._set_status_text_async(self.cadastro_status, "Nao foi possivel capturar o rosto.", "red")
                return
            ok = register_user(name, email, password)
            if not ok:
                self._set_status_text_async(self.cadastro_status, "Email ja cadastrado.", "red")
                return
            update_user_face(email, enc)
            self._set_status_text_async(self.cadastro_status, "Usuario cadastrado com face com sucesso!", "green")

        threading.Thread(target=worker, daemon=True).start()

    def _user_login_face(self):
        if not dependencies.get('face_recognition') or not dependencies.get('opencv'):
            self._set_status_text(self.cadastro_status, "Face_recognition ou OpenCV nao instalado.", "red")
            return

        def worker():
            self._set_status_text_async(self.cadastro_status, "Olhe para a camera para login facial...", "blue")
            self.after(0, lambda: self._open_face_scan_window("Login Facial"))
            def on_frame(frame, boxes):
                self.after(0, lambda f=frame, b=boxes: self._update_face_scan_frame(f, b))
            enc = capture_face_encoding(on_frame=on_frame)
            self.after(0, self._close_face_scan_window)
            if enc is None:
                self._set_status_text_async(self.cadastro_status, "Nao foi possivel capturar o rosto.", "red")
                return

            users = get_users_with_face()
            if not users:
                self._set_status_text_async(self.cadastro_status, "Nenhum usuario com face cadastrada.", "red")
                return

            known_encs = [u[2] for u in users]
            distances = face_recognition.face_distance(known_encs, enc)
            best_idx = int(np.argmin(distances))
            best_dist = float(distances[best_idx])

            if best_dist < 0.5:
                name = users[best_idx][0]
                self._set_status_text_async(self.cadastro_status, f"Bem-vindo, {name}!", "green")
                threading.Thread(target=speak_text, args=(f"OlÃ¡, estou ao seu dispor {name}.",), daemon=True).start()
            else:
                self._set_status_text_async(self.cadastro_status, "Rosto nao reconhecido.", "red")

        threading.Thread(target=worker, daemon=True).start()



    def _list_users(self):
        # VerificaÃ§Ã£o extra de seguranÃ§a (embora o botÃ£o esteja desabilitado)
        if self.btn_ver_usuarios.cget("state") == tk.DISABLED:
            messagebox.showerror("Acesso Negado", "VocÃª precisa fazer login como administrador primeiro.")
            return
            
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, email FROM users")
        users = cursor.fetchall()
        conn.close()
        
        if not users:
            messagebox.showinfo("UsuÃ¡rios", "Nenhum usuÃ¡rio cadastrado.")
            return
        
        # Criar uma janela popup para mostrar os usuÃ¡rios
        users_window = tk.Toplevel(self)
        users_window.title("UsuÃ¡rios Cadastrados - Admin")
        users_window.geometry("500x400")
        
        tk.Label(users_window, text="ðŸ‘‘ UsuÃ¡rios Cadastrados (Acesso Admin):", font=("Segoe UI", 12, "bold")).pack(pady=10)
        
        # Ãrea de texto para listar usuÃ¡rios
        text_area = scrolledtext.ScrolledText(users_window, wrap=tk.WORD, height=15)
        text_area.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        
        for user in users:
            text_area.insert("end", f"ID: {user[0]} | Nome: {user[1]} | Email: {user[2]}\n")
        
        text_area.config(state=tk.DISABLED)
        
        tk.Button(users_window, text="Fechar", command=users_window.destroy).pack(pady=5)

    def _build_tab_admin(self, parent):
        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(parent, text="Painel Administrativo", font=("Segoe UI", 20, "bold"), text_color=self.colors["text"]).pack(anchor="w", pady=(10, 6), padx=8)
            frame = ctk.CTkFrame(parent, fg_color="transparent")
        else:
            tk.Label(parent, text="Painel Administrativo", font=("Segoe UI", 14, "bold")).pack(anchor="w", pady=6)
            frame = tk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(frame, text="Usuario Admin", text_color=self.colors["text"]).pack(anchor="w")
            self.admin_user_entry = ctk.CTkEntry(frame)
            ctk.CTkLabel(frame, text="Senha Admin", text_color=self.colors["text"]).pack(anchor="w")
            self.admin_pass_entry = ctk.CTkEntry(frame, show="*")
        else:
            tk.Label(frame, text="Usuario Admin:").pack(anchor="w")
            self.admin_user_entry = tk.Entry(frame)
            tk.Label(frame, text="Senha Admin:").pack(anchor="w")
            self.admin_pass_entry = tk.Entry(frame, show="*")

        self.admin_user_entry.pack(fill=tk.X, pady=2)
        self.admin_pass_entry.pack(fill=tk.X, pady=2)

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent") if CUSTOMTK_AVAILABLE else tk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=8)

        if CUSTOMTK_AVAILABLE:
            self.btn_admin_login = ctk.CTkButton(btn_frame, text="Login Admin", command=self._admin_login, width=160)
            self.btn_ver_usuarios = ctk.CTkButton(btn_frame, text="Ver Usuarios", command=self._list_users, width=160, state=tk.DISABLED)
        else:
            self.btn_admin_login = tk.Button(btn_frame, text="Login Admin", command=self._admin_login)
            self.btn_ver_usuarios = tk.Button(btn_frame, text="Ver Usuarios", command=self._list_users, state=tk.DISABLED)
        self.btn_admin_login.pack(side=tk.LEFT, padx=4)
        self.btn_ver_usuarios.pack(side=tk.LEFT, padx=4)

        if CUSTOMTK_AVAILABLE:
            self.admin_status = ctk.CTkLabel(frame, text="Faca login como administrador para acessar as funcoes.", text_color=self.colors["info"])
        else:
            self.admin_status = tk.Label(frame, text="Faca login como administrador para acessar as funcoes.", fg="blue")
        self.admin_status.pack(pady=8)

        # Secao de exclusao de usuario
        if CUSTOMTK_AVAILABLE:
            ctk.CTkLabel(frame, text="Email do usuario para excluir", text_color=self.colors["text"]).pack(anchor="w")
            self.delete_email_entry = ctk.CTkEntry(frame)
        else:
            tk.Label(frame, text="Email do usuario para excluir:").pack(anchor="w")
            self.delete_email_entry = tk.Entry(frame)
        self.delete_email_entry.pack(fill=tk.X, pady=2)

        if CUSTOMTK_AVAILABLE:
            self.btn_delete_user = ctk.CTkButton(frame, text="Excluir Usuario", command=self._delete_user, width=200, state=tk.DISABLED)
        else:
            self.btn_delete_user = tk.Button(frame, text="Excluir Usuario", command=self._delete_user, state=tk.DISABLED)
        self.btn_delete_user.pack(anchor="w", pady=(6, 2))

    def _admin_login(self):
        user = self.admin_user_entry.get().strip()
        password = self.admin_pass_entry.get().strip()
        
        # Credenciais padrÃ£o
        if user == "Glove" and password == "gabrieL123456789":
            self._set_status_text(self.admin_status, "âœ… Login administrativo realizado com sucesso!", "green")
            self.btn_ver_usuarios.configure(state=tk.NORMAL)
            # Aqui vocÃª pode desbloquear outras funcionalidades admin
        else:
            self._set_status_text(self.admin_status, "âŒ Credenciais invÃ¡lidas.", "red")
            self.btn_ver_usuarios.configure(state=tk.DISABLED)
            self.btn_delete_user.configure(state=tk.DISABLED)
            state.admin_logged_in = False

    def _delete_user(self):
        if not state.admin_logged_in:
            messagebox.showerror("Acesso Negado", "Voce precisa fazer login como administrador primeiro.")
            return

        email = self.delete_email_entry.get().strip()
        if not email:
            messagebox.showwarning("Dados insuficientes", "Informe o email do usuario para excluir.")
            return

        confirm = messagebox.askyesno("Confirmar exclusao", f"Excluir usuario com email: {email}?")
        if not confirm:
            return

        removed = delete_user_by_email(email)
        if removed > 0:
            self._set_status_text(self.admin_status, "Usuario excluido com sucesso.", "green")
        else:
            self._set_status_text(self.admin_status, "Usuario nao encontrado.", "red")

    # ---------------- Controles da Aba Fala ----------------
    def _start_fala(self):
        if state.voice_running:
            self._fala_log("Sistema de fala jÃ¡ estÃ¡ em execuÃ§Ã£o.")
            return
            
        if not dependencies['vosk']:
            messagebox.showerror(
                "Erro de DependÃªncia", 
                "VOSK nÃ£o estÃ¡ instalado!\n\n"
                "Instale com: pip install vosk"
            )
            return
            
        if not dependencies['sounddevice']:
            messagebox.showerror(
                "Erro de DependÃªncia",
                "SoundDevice nÃ£o estÃ¡ instalado!\n\n"
                "Instale com: pip install sounddevice"
            )
            return

        try:
            self._fala_log("Carregando modelo VOSK...")
            load_vosk_model()
        except Exception as e:
            self._fala_log(f"âŒ Erro ao carregar modelo: {e}")
            messagebox.showerror("Erro do Modelo", str(e))
            return

        state.voice_running = True
        state.voice_continuous = False
        state.voice_stop.clear()
        state.voice_thread = threading.Thread(
            target=voice_thread_fn, 
            args=(self._ui_callback,), 
            daemon=True
        )
        state.voice_thread.start()
        self._fala_log("âœ… Sistema de fala iniciado.")

    def _stop_fala(self):
        if not state.voice_running:
            self._fala_log("Sistema de fala nÃ£o estÃ¡ rodando.")
            return
            
        state.voice_stop.set()
        state.voice_running = False
        state.voice_continuous = False
        state.voice_request.clear()
        self._fala_log("ðŸ›‘ Parando sistema de fala...")

    def _listen_now(self):
        if not state.voice_running:
            self._fala_log("âš ï¸ Sistema de fala nÃ£o estÃ¡ rodando - clique 'Iniciar Fala' primeiro.")
            return
        
        state.voice_continuous = True
        state.voice_request.set()
        self._fala_log("ðŸŽ¤ Escuta contÃ­nua ativada. SÃ³ para ao clicar em 'Parar Fala'.")

    def _fala_log(self, txt):
        self.fala_log.config(state=tk.NORMAL)
        ts = datetime.now().strftime("%H:%M:%S")
        self.fala_log.insert("end", f"[{ts}] {txt}\n")
        self.fala_log.see("end")
        self.fala_log.config(state=tk.DISABLED)

    # ---------------- Controles da Aba Gestos ----------------
    def _start_gestos(self):
        if state.gesture_running:
            self._append_system_log("Sistema de gestos jÃ¡ estÃ¡ em execuÃ§Ã£o")
            return
            
        if not dependencies['opencv'] or not dependencies['mediapipe']:
            messagebox.showerror(
                "Erro de DependÃªncia",
                "OpenCV ou MediaPipe nÃ£o instalados!\n\n"
                "Instale com:\n"
                "pip install opencv-python mediapipe"
            )
            return

        state.gesture_running = True
        state.gesture_stop.clear()
        state.gesture_thread = threading.Thread(
            target=gestures_thread_fn, 
            args=(self._ui_callback,), 
            daemon=True
        )
        state.gesture_thread.start()
        self._set_gestos_status("Executando", self.colors["ok_bg"])
        self.gestos_video_label.config(text="Iniciando cÃ¢mera...")

    def _stop_gestos(self):
        if not state.gesture_running:
            self._append_system_log("Sistema de gestos nÃ£o estÃ¡ rodando")
            return
            
        state.gesture_stop.set()
        state.gesture_running = False
        self._set_gestos_status("Parado", self.colors["stop_bg"])
        self.gestos_video_label.config(text="CÃ¢mera nÃ£o iniciada\nClique 'Iniciar Gestos'", image='')

    def _gestos_trigger_voice(self):
        try:
            state.gesture_to_voice.put_nowait("manual")
            self._append_system_log("âœ… Trigger manual enviado para voz")
        except Exception as e:
            self._append_system_log(f"âŒ Erro no trigger: {e}")

    # ---------------- Sistema de UI ----------------
    def _ui_callback(self, typ, data):
        self._ui_queue.put((typ, data))

    def _process_ui_queue(self):
        try:
            while True:
                typ, data = self._ui_queue.get_nowait()
                if typ == "log":
                    self._append_system_log(data)
                elif typ == "video":
                    if data:
                        self.gestos_video_label.config(image=data, text="")
                        self.gestos_video_label.image = data  # Manter referÃªncia
                    else:
                        self.gestos_video_label.config(image='', text="CÃ¢mera nÃ£o disponÃ­vel")
                elif typ == "recognized":
                    self.recognized_label.config(text=data)
                elif typ == "response":
                    self.response_label.config(text=data)
        except queue.Empty:
            pass
        self.after(100, self._process_ui_queue)

    def _append_system_log(self, txt):
        """Adiciona mensagem ao log do sistema"""
        try:
            self.fala_log.config(state=tk.NORMAL)
            ts = datetime.now().strftime("%H:%M:%S")
            self.fala_log.insert("end", f"[{ts}] {txt}\n")
            self.fala_log.see("end")
            self.fala_log.config(state=tk.DISABLED)
        except Exception:
            pass

    def _on_close(self):
        if state.voice_running:
            state.voice_stop.set()
            state.voice_running = False
        if state.gesture_running:
            state.gesture_stop.set()
            state.gesture_running = False
            
        time.sleep(0.3)
        self.destroy()

def main():
    app = KassandraTabsApp()
    app.mainloop()

if __name__ == "__main__":
    main()

