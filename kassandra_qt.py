#!/usr/bin/env python3
# PySide6 migration for Kassandra

import sys
import threading
import time
import math
import webbrowser

from PySide6 import QtCore, QtGui, QtWidgets

import kassandra as core


class UiSignals(QtCore.QObject):
    log = QtCore.Signal(str)
    recognized = QtCore.Signal(str)
    response = QtCore.Signal(str)
    video = QtCore.Signal(QtGui.QImage)


class FaceScanDialog(QtWidgets.QDialog):
    frame_ready = QtCore.Signal(QtGui.QImage)

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFixedSize(520, 420)
        self.label = QtWidgets.QLabel("Inicializando camera...")
        self.label.setAlignment(QtCore.Qt.AlignCenter)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.label)
        self.frame_ready.connect(self.update_frame)

    def update_frame(self, image: QtGui.QImage):
        pix = QtGui.QPixmap.fromImage(image)
        self.label.setPixmap(pix)


class AvatarWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(260)
        self._phase = 0.0
        self._scan = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(70)

    def _tick(self):
        self._phase += 0.45
        self._scan += 0.01
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)

        w = max(self.width(), 480)
        h = max(self.height(), 260)
        cx = w * 0.50
        cy = h * 0.52
        r = min(w, h) * 0.38

        bg = QtGui.QColor("#0b1220")
        grid = QtGui.QColor("#0f1b2e")
        wire = QtGui.QColor("#4adfda")
        wire_soft = QtGui.QColor("#2abfb9")
        glow = QtGui.QColor("#7df3ee")

        painter.fillRect(0, 0, w, h, bg)

        # Subtle grid
        step = max(20, int(min(w, h) * 0.045))
        pen_grid = QtGui.QPen(grid, 1)
        painter.setPen(pen_grid)
        for x in range(0, int(w), step):
            painter.drawLine(x, 0, x, h)
        for y in range(0, int(h), step):
            painter.drawLine(0, y, w, y)

        # Glow scanline
        scan_x = int((self._scan % 1.0) * w)
        pen_scan = QtGui.QPen(glow, 2)
        painter.setPen(pen_scan)
        painter.drawLine(scan_x, 0, scan_x, h)
        painter.setPen(QtGui.QPen(glow, 1))
        painter.drawLine(scan_x - 3, 0, scan_x - 3, h)
        painter.drawLine(scan_x + 3, 0, scan_x + 3, h)

        # Head silhouette (slight 3D tilt)
        painter.setPen(QtGui.QPen(wire, 2))
        painter.drawEllipse(QtCore.QRectF(cx - r * 0.88, cy - r * 1.05, r * 1.72, r * 2.1))

        # 2.5D shading (fake depth)
        grad = QtGui.QRadialGradient(QtCore.QPointF(cx - r * 0.25, cy - r * 0.35), r * 1.25)
        grad.setColorAt(0.0, QtGui.QColor(20, 120, 125, 40))
        grad.setColorAt(0.4, QtGui.QColor(10, 60, 70, 20))
        grad.setColorAt(1.0, QtGui.QColor(2, 6, 12, 0))
        painter.setBrush(grad)
        painter.setPen(QtCore.Qt.NoPen)
        painter.drawEllipse(QtCore.QRectF(cx - r * 0.88, cy - r * 1.05, r * 1.72, r * 2.1))

        shadow = QtGui.QRadialGradient(QtCore.QPointF(cx + r * 0.35, cy + r * 0.45), r * 1.1)
        shadow.setColorAt(0.0, QtGui.QColor(2, 6, 12, 120))
        shadow.setColorAt(0.6, QtGui.QColor(2, 6, 12, 40))
        shadow.setColorAt(1.0, QtGui.QColor(2, 6, 12, 0))
        painter.setBrush(shadow)
        painter.setPen(QtCore.Qt.NoPen)
        painter.drawEllipse(QtCore.QRectF(cx - r * 0.88, cy - r * 1.05, r * 1.72, r * 2.1))

        # Meridians (denser mesh)
        painter.setPen(QtGui.QPen(wire_soft, 1))
        for p in (-0.78, -0.62, -0.46, -0.3, -0.14, 0.0, 0.14, 0.3, 0.46, 0.62, 0.78):
            rx = r * (0.88 - abs(p) * 0.20)
            painter.drawEllipse(QtCore.QRectF(cx - rx, cy - r * 1.02, rx * 2, r * 2.04))

        # Parallels (denser mesh)
        for p in (-0.88, -0.7, -0.52, -0.36, -0.2, -0.05, 0.1, 0.25, 0.4, 0.55, 0.7, 0.86):
            ry = r * (1.0 - abs(p) * 0.33) * 0.10
            y = cy + p * r
            painter.drawEllipse(QtCore.QRectF(cx - r * 0.88, y - ry, r * 1.76, ry * 2))

        # Facial features
        eye_y = cy - r * 0.18
        eye_rx = r * 0.20
        eye_ry = r * 0.10
        lx = cx - r * 0.30
        rx = cx + r * 0.30
        painter.setPen(QtGui.QPen(wire, 2))
        painter.drawEllipse(QtCore.QRectF(lx - eye_rx, eye_y - eye_ry, eye_rx * 2, eye_ry * 2))
        painter.drawEllipse(QtCore.QRectF(rx - eye_rx, eye_y - eye_ry, eye_rx * 2, eye_ry * 2))
        # Eye glow
        eye_glow = QtGui.QRadialGradient(QtCore.QPointF(lx, eye_y), eye_rx * 1.6)
        eye_glow.setColorAt(0.0, QtGui.QColor(125, 243, 238, 90))
        eye_glow.setColorAt(1.0, QtGui.QColor(125, 243, 238, 0))
        painter.setBrush(eye_glow)
        painter.setPen(QtCore.Qt.NoPen)
        painter.drawEllipse(QtCore.QRectF(lx - eye_rx * 1.2, eye_y - eye_ry * 1.4, eye_rx * 2.4, eye_ry * 2.8))
        eye_glow = QtGui.QRadialGradient(QtCore.QPointF(rx, eye_y), eye_rx * 1.6)
        eye_glow.setColorAt(0.0, QtGui.QColor(125, 243, 238, 90))
        eye_glow.setColorAt(1.0, QtGui.QColor(125, 243, 238, 0))
        painter.setBrush(eye_glow)
        painter.drawEllipse(QtCore.QRectF(rx - eye_rx * 1.2, eye_y - eye_ry * 1.4, eye_rx * 2.4, eye_ry * 2.8))
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.setPen(QtGui.QPen(wire, 2))
        # Brows
        painter.drawArc(QtCore.QRectF(lx - eye_rx * 1.1, eye_y - eye_ry * 2.4, eye_rx * 2.2, eye_ry * 1.6), 0, 180 * 16)
        painter.drawArc(QtCore.QRectF(rx - eye_rx * 1.1, eye_y - eye_ry * 2.4, eye_rx * 2.2, eye_ry * 1.6), 0, 180 * 16)

        # Nose
        painter.drawLine(cx, cy - r * 0.02, cx - r * 0.10, cy + r * 0.24)
        painter.drawLine(cx, cy - r * 0.02, cx + r * 0.10, cy + r * 0.24)
        painter.drawLine(cx - r * 0.10, cy + r * 0.24, cx + r * 0.10, cy + r * 0.24)

        speaking = core.is_voice_speaking()
        if speaking:
            mouth_open = 9 + int(abs(math.sin(self._phase)) * 24)
            status_text = "Modo: Falando"
            status_color = QtGui.QColor("#86efac")
        else:
            mouth_open = 5
            status_text = "Modo: Ocioso"
            status_color = QtGui.QColor("#cbd5e1")

        mouth_w = r * 0.55
        mouth_h = max(5, mouth_open)
        mouth_y = cy + r * 0.45
        painter.setPen(QtGui.QPen(wire, 2))
        painter.drawEllipse(QtCore.QRectF(cx - mouth_w / 2, mouth_y - mouth_h / 2, mouth_w, mouth_h))
        painter.setPen(QtGui.QPen(wire, 1))
        painter.drawLine(cx - mouth_w * 0.45, mouth_y, cx + mouth_w * 0.45, mouth_y)

        # Cheek contours
        painter.setPen(QtGui.QPen(wire_soft, 1))
        painter.drawArc(QtCore.QRectF(cx - r * 0.65, cy - r * 0.05, r * 0.6, r * 0.55), 30 * 16, 120 * 16)
        painter.drawArc(QtCore.QRectF(cx + r * 0.05, cy - r * 0.05, r * 0.6, r * 0.55), 30 * 16, 120 * 16)

        painter.setPen(QtGui.QPen(status_color))
        painter.setFont(QtGui.QFont("Segoe UI", 11, QtGui.QFont.Bold))
        painter.drawText(QtCore.QRectF(0, h - 28, w, 20), QtCore.Qt.AlignCenter, status_text)


class KassandraQt(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kassandra - PySide6")
        self.resize(1200, 820)

        core.create_users_table()
        core.ensure_face_column()

        self.signals = UiSignals()
        self.signals.log.connect(self._append_log)
        self.signals.recognized.connect(self._set_recognized)
        self.signals.response.connect(self._set_response)
        self.signals.video.connect(self._set_video)

        self._build_ui()
        self._apply_theme()

    def _build_ui(self):
        root = QtWidgets.QWidget()
        self.setCentralWidget(root)
        root_layout = QtWidgets.QHBoxLayout(root)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(12)

        # Sidebar
        self.sidebar = QtWidgets.QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(220)
        sidebar_layout = QtWidgets.QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(12, 12, 12, 12)
        sidebar_layout.setSpacing(10)

        title = QtWidgets.QLabel("Kassandra")
        title.setObjectName("SidebarTitle")
        subtitle = QtWidgets.QLabel("Command Center")
        subtitle.setObjectName("SidebarSubtitle")
        sidebar_layout.addWidget(title)
        sidebar_layout.addWidget(subtitle)

        self.nav_voice = self._make_nav_button("Fala", "VOICE")
        self.nav_gestures = self._make_nav_button("Gestos", "GESTURES")
        self.nav_users = self._make_nav_button("Usuarios", "USERS")
        self.nav_chat = self._make_nav_button("Chat", "CHAT")
        self.nav_admin = self._make_nav_button("Admin", "ADMIN")
        sidebar_layout.addWidget(self.nav_voice)
        sidebar_layout.addWidget(self.nav_gestures)
        sidebar_layout.addWidget(self.nav_users)
        sidebar_layout.addWidget(self.nav_chat)
        sidebar_layout.addWidget(self.nav_admin)
        sidebar_layout.addStretch(1)

        # Content
        self.pages = QtWidgets.QStackedWidget()
        self.page_voice = QtWidgets.QWidget()
        self.page_gestures = QtWidgets.QWidget()
        self.page_users = QtWidgets.QWidget()
        self.page_admin = QtWidgets.QWidget()
        self.page_chat = QtWidgets.QWidget()
        self.pages.addWidget(self.page_voice)
        self.pages.addWidget(self.page_gestures)
        self.pages.addWidget(self.page_users)
        self.pages.addWidget(self.page_chat)
        self.pages.addWidget(self.page_admin)

        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(self.pages, 1)

        self._build_voice_tab()
        self._build_gestures_tab()
        self._build_users_tab()
        self._build_chat_tab()
        self._build_admin_tab()

        self._set_active_page(0)

    def _apply_theme(self):
        # Blue/black/white palette
        self.setStyleSheet("""
            QWidget {
                background: #0b1220;
                color: #e5e7eb;
                font-family: "Segoe UI";
                font-size: 12px;
            }
            #Sidebar {
                background: #0f172a;
                border-radius: 10px;
            }
            #SidebarTitle {
                font-size: 18px;
                font-weight: 700;
                color: #ffffff;
            }
            #SidebarSubtitle {
                font-size: 11px;
                color: #93a3c1;
                margin-bottom: 8px;
            }
            QPushButton {
                background: #1e3a8a;
                border: 1px solid #1f3b7a;
                padding: 8px 12px;
                border-radius: 8px;
            }
            QPushButton:hover {
                background: #2563eb;
            }
            QPushButton:pressed {
                background: #1d4ed8;
            }
            QPushButton#NavActive {
                background: #3b82f6;
                border: 1px solid #60a5fa;
            }
            QLineEdit, QTextEdit {
                background: #0f172a;
                border: 1px solid #1f2a44;
                border-radius: 6px;
                padding: 6px;
            }
            QLabel#SectionTitle {
                font-size: 13px;
                font-weight: 700;
                color: #ffffff;
            }
            QLabel#StatusBadge {
                background: #1e293b;
                border: 1px solid #334155;
                padding: 4px 8px;
                border-radius: 999px;
                font-weight: 600;
            }
            #ChatHeader {
                background: #0f172a;
                border: 1px solid #1f2a44;
                border-radius: 10px;
            }
            #ChatHeader QPushButton, #ChatHeader QToolButton {
                background: transparent;
                border: none;
                color: #e5e7eb;
                font-size: 14px;
                padding: 6px 8px;
            }
            #ChatLog {
                background: #0b1220;
                border: 1px solid #1f2a44;
                border-radius: 10px;
                padding: 8px;
            }
            #ChatInputWrap {
                background: #0f172a;
                border: 1px solid #1f2a44;
                border-radius: 16px;
                padding: 6px 10px;
            }
            #ChatInput {
                background: transparent;
                border: none;
                color: #e5e7eb;
                padding: 6px;
                font-size: 13px;
            }
            #ChatSendBtn {
                background: #1e3a8a;
                border: 1px solid #1f3b7a;
                border-radius: 12px;
                padding: 6px 12px;
            }
            #ChatSendBtn:hover {
                background: #2563eb;
            }
        """)

    def _make_nav_button(self, text, key):
        btn = QtWidgets.QPushButton(text)
        btn.setCheckable(True)
        btn.clicked.connect(lambda: self._nav_clicked(key))
        return btn

    def _nav_clicked(self, key):
        mapping = {
            "VOICE": 0,
            "GESTURES": 1,
            "USERS": 2,
            "CHAT": 3,
            "ADMIN": 4
        }
        self._set_active_page(mapping[key])

    def _set_active_page(self, idx):
        self.pages.setCurrentIndex(idx)
        for i, btn in enumerate([self.nav_voice, self.nav_gestures, self.nav_users, self.nav_chat, self.nav_admin]):
            btn.setChecked(i == idx)
            btn.setObjectName("NavActive" if i == idx else "")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _build_voice_tab(self):
        layout = QtWidgets.QVBoxLayout(self.page_voice)

        btn_row = QtWidgets.QHBoxLayout()
        self.btn_voice_start = QtWidgets.QPushButton("Iniciar Fala")
        self.btn_voice_stop = QtWidgets.QPushButton("Parar Fala")
        self.btn_voice_listen = QtWidgets.QPushButton("Ouvir Agora")
        self.voice_status = QtWidgets.QLabel("Parado")
        self.voice_status.setObjectName("StatusBadge")
        btn_row.addWidget(self.btn_voice_start)
        btn_row.addWidget(self.btn_voice_stop)
        btn_row.addWidget(self.btn_voice_listen)
        btn_row.addStretch(1)
        btn_row.addWidget(self.voice_status)
        layout.addLayout(btn_row)

        self.avatar = AvatarWidget()
        layout.addWidget(self.avatar, 1)

        self.recognized_label = QtWidgets.QLabel("-")
        self.response_label = QtWidgets.QLabel("-")
        self.recognized_label.setWordWrap(True)
        self.response_label.setWordWrap(True)
        label_rec = QtWidgets.QLabel("Texto Reconhecido:")
        label_rec.setObjectName("SectionTitle")
        layout.addWidget(label_rec)
        layout.addWidget(self.recognized_label)
        label_resp = QtWidgets.QLabel("Resposta:")
        label_resp.setObjectName("SectionTitle")
        layout.addWidget(label_resp)
        layout.addWidget(self.response_label)

        label_log = QtWidgets.QLabel("Log do Sistema:")
        label_log.setObjectName("SectionTitle")
        layout.addWidget(label_log)
        self.voice_log = QtWidgets.QTextEdit()
        self.voice_log.setReadOnly(True)
        self.voice_log.setFixedHeight(120)
        layout.addWidget(self.voice_log)

        self.btn_voice_start.clicked.connect(self._start_voice)
        self.btn_voice_stop.clicked.connect(self._stop_voice)
        self.btn_voice_listen.clicked.connect(self._listen_now)

    def _build_gestures_tab(self):
        layout = QtWidgets.QHBoxLayout(self.page_gestures)
        self.video_label = QtWidgets.QLabel("Camera nao iniciada")
        self.video_label.setAlignment(QtCore.Qt.AlignCenter)
        self.video_label.setMinimumSize(640, 480)

        controls = QtWidgets.QVBoxLayout()
        self.btn_gesture_start = QtWidgets.QPushButton("Iniciar Gestos")
        self.btn_gesture_stop = QtWidgets.QPushButton("Parar Gestos")
        self.btn_gesture_voice = QtWidgets.QPushButton("Ativar Voz")
        self.gesture_status = QtWidgets.QLabel("Parado")
        self.gesture_status.setObjectName("StatusBadge")
        controls.addWidget(self.btn_gesture_start)
        controls.addWidget(self.btn_gesture_stop)
        controls.addWidget(self.btn_gesture_voice)
        controls.addWidget(self.gesture_status)
        controls.addStretch(1)

        layout.addWidget(self.video_label, 1)
        layout.addLayout(controls)

        self.btn_gesture_start.clicked.connect(self._start_gestures)
        self.btn_gesture_stop.clicked.connect(self._stop_gestures)
        self.btn_gesture_voice.clicked.connect(self._trigger_voice)

    def _build_users_tab(self):
        layout = QtWidgets.QVBoxLayout(self.page_users)

        self.name_entry = QtWidgets.QLineEdit()
        self.email_entry = QtWidgets.QLineEdit()
        self.pass_entry = QtWidgets.QLineEdit()
        self.pass_entry.setEchoMode(QtWidgets.QLineEdit.Password)

        label_name = QtWidgets.QLabel("Nome")
        label_name.setObjectName("SectionTitle")
        layout.addWidget(label_name)
        layout.addWidget(self.name_entry)
        label_email = QtWidgets.QLabel("Email")
        label_email.setObjectName("SectionTitle")
        layout.addWidget(label_email)
        layout.addWidget(self.email_entry)
        label_pass = QtWidgets.QLabel("Senha")
        label_pass.setObjectName("SectionTitle")
        layout.addWidget(label_pass)
        layout.addWidget(self.pass_entry)

        row = QtWidgets.QHBoxLayout()
        self.btn_register = QtWidgets.QPushButton("Cadastrar")
        self.btn_login = QtWidgets.QPushButton("Login")
        self.btn_register_face = QtWidgets.QPushButton("Cadastrar com Face")
        self.btn_login_face = QtWidgets.QPushButton("Login com Face")
        row.addWidget(self.btn_register)
        row.addWidget(self.btn_login)
        row.addWidget(self.btn_register_face)
        row.addWidget(self.btn_login_face)
        layout.addLayout(row)

        self.user_status = QtWidgets.QLabel("")
        self.user_status.setObjectName("StatusBadge")
        layout.addWidget(self.user_status)

        self.btn_register.clicked.connect(self._user_register)
        self.btn_login.clicked.connect(self._user_login)
        self.btn_register_face.clicked.connect(self._user_register_face)
        self.btn_login_face.clicked.connect(self._user_login_face)

    def _build_chat_tab(self):
        layout = QtWidgets.QVBoxLayout(self.page_chat)

        header = QtWidgets.QFrame()
        header.setObjectName("ChatHeader")
        header_layout = QtWidgets.QHBoxLayout(header)
        header_layout.setContentsMargins(10, 6, 10, 6)
        header_layout.setSpacing(6)
        btn_menu = QtWidgets.QToolButton()
        btn_menu.setText("≡")
        title = QtWidgets.QLabel("Chat com a IA")
        title.setObjectName("SectionTitle")
        btn_new = QtWidgets.QToolButton()
        btn_new.setText("+")
        btn_share = QtWidgets.QToolButton()
        btn_share.setText("↗")
        header_layout.addWidget(btn_menu)
        header_layout.addWidget(title)
        header_layout.addStretch(1)
        header_layout.addWidget(btn_new)
        header_layout.addWidget(btn_share)
        layout.addWidget(header)

        self.chat_log = QtWidgets.QTextBrowser()
        self.chat_log.setReadOnly(True)
        self.chat_log.setObjectName("ChatLog")
        layout.addWidget(self.chat_log, 1)

        input_wrap = QtWidgets.QFrame()
        input_wrap.setObjectName("ChatInputWrap")
        input_layout = QtWidgets.QHBoxLayout(input_wrap)
        input_layout.setContentsMargins(8, 4, 8, 4)
        input_layout.setSpacing(6)
        self.chat_input = QtWidgets.QLineEdit()
        self.chat_input.setObjectName("ChatInput")
        self.chat_input.setPlaceholderText("Digite sua pergunta...")
        self.chat_send = QtWidgets.QPushButton("Enviar")
        self.chat_send.setObjectName("ChatSendBtn")
        self.chat_google = QtWidgets.QPushButton("Google")
        self.chat_google.setObjectName("ChatSendBtn")
        input_layout.addWidget(self.chat_input, 1)
        input_layout.addWidget(self.chat_google)
        input_layout.addWidget(self.chat_send)
        layout.addWidget(input_wrap)

        self.chat_send.clicked.connect(self._send_chat)
        self.chat_input.returnPressed.connect(self._send_chat)
        self.chat_google.clicked.connect(self._open_google_from_chat)

    def _build_admin_tab(self):
        layout = QtWidgets.QVBoxLayout(self.page_admin)

        self.admin_user = QtWidgets.QLineEdit()
        self.admin_pass = QtWidgets.QLineEdit()
        self.admin_pass.setEchoMode(QtWidgets.QLineEdit.Password)
        label_admin = QtWidgets.QLabel("Usuario Admin")
        label_admin.setObjectName("SectionTitle")
        layout.addWidget(label_admin)
        layout.addWidget(self.admin_user)
        label_admin_pass = QtWidgets.QLabel("Senha Admin")
        label_admin_pass.setObjectName("SectionTitle")
        layout.addWidget(label_admin_pass)
        layout.addWidget(self.admin_pass)

        row = QtWidgets.QHBoxLayout()
        self.btn_admin_login = QtWidgets.QPushButton("Login Admin")
        self.btn_admin_list = QtWidgets.QPushButton("Ver Usuarios")
        self.btn_admin_list.setEnabled(False)
        row.addWidget(self.btn_admin_login)
        row.addWidget(self.btn_admin_list)
        layout.addLayout(row)

        label_delete = QtWidgets.QLabel("Email do usuario para excluir")
        label_delete.setObjectName("SectionTitle")
        layout.addWidget(label_delete)
        self.delete_email = QtWidgets.QLineEdit()
        layout.addWidget(self.delete_email)
        self.btn_admin_delete = QtWidgets.QPushButton("Excluir Usuario")
        self.btn_admin_delete.setEnabled(False)
        layout.addWidget(self.btn_admin_delete)

        self.admin_status = QtWidgets.QLabel("")
        self.admin_status.setObjectName("StatusBadge")
        layout.addWidget(self.admin_status)

        self.btn_admin_login.clicked.connect(self._admin_login)
        self.btn_admin_list.clicked.connect(self._list_users)
        self.btn_admin_delete.clicked.connect(self._delete_user)

    # ------- UI callbacks -------
    def _append_log(self, txt):
        # Basic level coloring
        color = "#e5e7eb"
        if "Erro" in txt or "❌" in txt or "erro" in txt.lower():
            color = "#f87171"
        elif "✅" in txt or "sucesso" in txt.lower():
            color = "#34d399"
        elif "🎤" in txt or "Gravando" in txt:
            color = "#60a5fa"
        self.voice_log.append(f"<span style='color:{color}'>{txt}</span>")

    def _append_chat(self, who, text, side="left"):
        role_color = "#93a3c1" if side == "left" else "#bfdbfe"
        html = f"""
        <div style='margin:10px 0;'>
          <div style='color:{role_color}; font-size:12px; margin-bottom:4px;'>{who}</div>
          <div style='color:#e5e7eb; font-size:14px; line-height:1.6;'>{text}</div>
        </div>
        """
        self.chat_log.append(html)

    def _send_chat(self):
        question = self.chat_input.text().strip()
        if not question:
            return
        self.chat_input.clear()
        self._append_chat("Você", question, side="right")

        # Resposta: tenta conhecimento externo (Wikipedia) se for pergunta
        if core.should_use_web_answer(question):
            answer = core.fetch_wiki_answer(question)
            if answer:
                self._append_chat("IA", f"{answer} <span style='color:#93a3c1'>(Wikipedia)</span>", side="left")
                return

        # Fallback local
        answer = core.generate_local_response(question)
        self._append_chat("IA", answer, side="left")

    def _open_google_from_chat(self):
        q = self.chat_input.text().strip()
        if not q:
            return
        url = "https://www.google.com/search?q=" + QtCore.QUrl.toPercentEncoding(q).data().decode("utf-8")
        webbrowser.open(url)

    def _set_recognized(self, txt):
        self.recognized_label.setText(txt)

    def _set_response(self, txt):
        self.response_label.setText(txt)

    def _set_video(self, img: QtGui.QImage):
        self.video_label.setPixmap(QtGui.QPixmap.fromImage(img))

    # ------- Voice -------
    def _ui_callback(self, typ, data):
        if typ == "log":
            self.signals.log.emit(str(data))
        elif typ == "recognized":
            self.signals.recognized.emit(str(data))
        elif typ == "response":
            self.signals.response.emit(str(data))
        elif typ == "video":
            if isinstance(data, QtGui.QImage):
                self.signals.video.emit(data)

    def _start_voice(self):
        if core.state.voice_running:
            self._append_log("Sistema de fala já está em execução.")
            return
        if not core.dependencies.get("vosk"):
            QtWidgets.QMessageBox.critical(self, "Erro", "VOSK não instalado.")
            return
        if not core.dependencies.get("sounddevice"):
            QtWidgets.QMessageBox.critical(self, "Erro", "SoundDevice não instalado.")
            return

        try:
            core.load_vosk_model()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Erro do Modelo", str(e))
            return

        core.state.voice_running = True
        core.state.voice_continuous = False
        core.state.voice_stop.clear()
        t = threading.Thread(target=core.voice_thread_fn, args=(self._ui_callback,), daemon=True)
        t.start()
        self.voice_status.setText("Executando")
        self._append_log("Sistema de fala iniciado.")

    def _stop_voice(self):
        core.state.voice_stop.set()
        core.state.voice_running = False
        core.state.voice_continuous = False
        core.state.voice_request.clear()
        self.voice_status.setText("Parado")
        self._append_log("Parando sistema de fala...")

    def _listen_now(self):
        if not core.state.voice_running:
            self._append_log("Sistema de fala não está rodando.")
            return
        core.state.voice_continuous = True
        core.state.voice_request.set()
        self._append_log("Escuta contínua ativada.")

    # ------- Gestures -------
    def _start_gestures(self):
        if core.state.gesture_running:
            return
        if not core.dependencies.get("opencv") or not core.dependencies.get("mediapipe"):
            QtWidgets.QMessageBox.critical(self, "Erro", "OpenCV/MediaPipe não instalados.")
            return
        core.state.gesture_running = True
        core.state.gesture_stop.clear()
        t = threading.Thread(target=self._gestures_loop, daemon=True)
        t.start()
        self.gesture_status.setText("Executando")

    def _stop_gestures(self):
        core.state.gesture_stop.set()
        core.state.gesture_running = False
        self.video_label.setText("Camera nao iniciada")
        self.gesture_status.setText("Parado")

    def _trigger_voice(self):
        try:
            core.state.gesture_to_voice.put_nowait("manual")
        except Exception:
            pass

    def _gestures_loop(self):
        import cv2
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW) if core.os.name == "nt" else cv2.VideoCapture(0)
        if not cap.isOpened():
            return
        controller = core.GestureController()
        try:
            while core.state.gesture_running and not core.state.gesture_stop.is_set():
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.02)
                    continue
                frame = controller.detect_gestures(frame, self._ui_callback)
                frame = cv2.resize(frame, (640, 480))
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = rgb.shape
                img = QtGui.QImage(rgb.data, w, h, ch * w, QtGui.QImage.Format_RGB888)
                self.signals.video.emit(img.copy())
                time.sleep(0.01)
        finally:
            cap.release()

    # ------- Users -------
    def _user_register(self):
        name = self.name_entry.text().strip()
        email = self.email_entry.text().strip()
        password = self.pass_entry.text().strip()
        if not name or not email or not password:
            self.user_status.setText("Preencha todos os campos.")
            return
        ok = core.register_user(name, email, password)
        self.user_status.setText("Usuario cadastrado com sucesso!" if ok else "Email ja cadastrado.")

    def _user_login(self):
        email = self.email_entry.text().strip()
        password = self.pass_entry.text().strip()
        name = core.login_user(email, password)
        if name:
            self.user_status.setText(f"Bem-vindo, {name}!")
            threading.Thread(target=core.speak_text, args=(f"Olá, estou ao seu dispor {name}.",), daemon=True).start()
        else:
            self.user_status.setText("Email ou senha incorretos.")

    def _user_register_face(self):
        name = self.name_entry.text().strip()
        email = self.email_entry.text().strip()
        password = self.pass_entry.text().strip()
        if not name or not email or not password:
            self.user_status.setText("Preencha todos os campos.")
            return
        if not core.dependencies.get("face_recognition") or not core.dependencies.get("opencv"):
            self.user_status.setText("face_recognition ou OpenCV não instalado.")
            return

        dialog = FaceScanDialog("Cadastro Facial", self)
        dialog.show()

        def on_frame(frame, boxes):
            import cv2
            frame_draw = frame.copy()
            for (top, right, bottom, left) in boxes:
                cv2.rectangle(frame_draw, (left, top), (right, bottom), (0, 255, 0), 2)
            frame_draw = cv2.resize(frame_draw, (480, 360))
            rgb = cv2.cvtColor(frame_draw, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            img = QtGui.QImage(rgb.data, w, h, ch * w, QtGui.QImage.Format_RGB888)
            dialog.frame_ready.emit(img.copy())

        def worker():
            enc = core.capture_face_encoding(on_frame=on_frame)
            QtCore.QMetaObject.invokeMethod(dialog, "close", QtCore.Qt.QueuedConnection)
            if enc is None:
                self.user_status.setText("Nao foi possivel capturar o rosto.")
                return
            ok = core.register_user(name, email, password)
            if not ok:
                self.user_status.setText("Email ja cadastrado.")
                return
            core.update_user_face(email, enc)
            self.user_status.setText("Usuario cadastrado com face com sucesso!")

        threading.Thread(target=worker, daemon=True).start()

    def _user_login_face(self):
        if not core.dependencies.get("face_recognition") or not core.dependencies.get("opencv"):
            self.user_status.setText("face_recognition ou OpenCV não instalado.")
            return

        dialog = FaceScanDialog("Login Facial", self)
        dialog.show()

        def on_frame(frame, boxes):
            import cv2
            frame_draw = frame.copy()
            for (top, right, bottom, left) in boxes:
                cv2.rectangle(frame_draw, (left, top), (right, bottom), (0, 255, 0), 2)
            frame_draw = cv2.resize(frame_draw, (480, 360))
            rgb = cv2.cvtColor(frame_draw, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb.shape
            img = QtGui.QImage(rgb.data, w, h, ch * w, QtGui.QImage.Format_RGB888)
            dialog.frame_ready.emit(img.copy())

        def worker():
            enc = core.capture_face_encoding(on_frame=on_frame)
            QtCore.QMetaObject.invokeMethod(dialog, "close", QtCore.Qt.QueuedConnection)
            if enc is None:
                self.user_status.setText("Nao foi possivel capturar o rosto.")
                return
            users = core.get_users_with_face()
            if not users:
                self.user_status.setText("Nenhum usuario com face cadastrada.")
                return
            known_encs = [u[2] for u in users]
            distances = core.face_recognition.face_distance(known_encs, enc)
            best_idx = int(core.np.argmin(distances))
            best_dist = float(distances[best_idx])
            if best_dist <= core.FACE_MATCH_THRESHOLD:
                name = users[best_idx][0]
                self.user_status.setText(f"Bem-vindo, {name}!")
                threading.Thread(target=core.speak_text, args=(f"Olá, estou ao seu dispor {name}.",), daemon=True).start()
            else:
                self.user_status.setText(f"Rosto nao reconhecido. Distancia: {best_dist:.2f}")

        threading.Thread(target=worker, daemon=True).start()

    # ------- Admin -------
    def _admin_login(self):
        user = self.admin_user.text().strip()
        password = self.admin_pass.text().strip()
        if user == "Glove" and password == "gabrieL123456789":
            self.admin_status.setText("Login admin OK")
            self.btn_admin_list.setEnabled(True)
            self.btn_admin_delete.setEnabled(True)
            core.state.admin_logged_in = True
        else:
            self.admin_status.setText("Credenciais invalidas.")
            self.btn_admin_list.setEnabled(False)
            self.btn_admin_delete.setEnabled(False)
            core.state.admin_logged_in = False

    def _list_users(self):
        if not core.state.admin_logged_in:
            QtWidgets.QMessageBox.critical(self, "Acesso Negado", "Login admin necessario.")
            return
        conn = core.connect_db()
        cur = conn.cursor()
        cur.execute("SELECT id, name, email FROM users")
        rows = cur.fetchall()
        conn.close()
        msg = "\n".join([f"ID: {r[0]} | Nome: {r[1]} | Email: {r[2]}" for r in rows]) or "Nenhum usuario."
        QtWidgets.QMessageBox.information(self, "Usuarios", msg)

    def _delete_user(self):
        if not core.state.admin_logged_in:
            QtWidgets.QMessageBox.critical(self, "Acesso Negado", "Login admin necessario.")
            return
        email = self.delete_email.text().strip()
        if not email:
            QtWidgets.QMessageBox.warning(self, "Dados insuficientes", "Informe o email.")
            return
        ok = QtWidgets.QMessageBox.question(self, "Confirmar", f"Excluir usuario: {email}?")
        if ok != QtWidgets.QMessageBox.Yes:
            return
        removed = core.delete_user_by_email(email)
        self.admin_status.setText("Usuario excluido." if removed > 0 else "Usuario nao encontrado.")


def main():
    app = QtWidgets.QApplication(sys.argv)
    window = KassandraQt()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
