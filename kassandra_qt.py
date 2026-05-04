#!/usr/bin/env python3
# PySide6 migration for Kassandra

import sys
import os
import threading
import time
import math
import webbrowser
import re
import unicodedata

import numpy as np

from PySide6 import QtCore, QtGui, QtWidgets

import kassandra as core


class UiSignals(QtCore.QObject):
    log = QtCore.Signal(str)
    recognized = QtCore.Signal(str)
    response = QtCore.Signal(str)
    video = QtCore.Signal(QtGui.QImage)
    deadeyes_video = QtCore.Signal(QtGui.QImage)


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


class KnifeInHandDetector:
    def __init__(self):
        self.enabled = False
        self.status_message = "Detector de objetos inativo."
        self.model_path = None
        self.net = None
        self.yolo_model = None
        self.detector_backend = None
        self.hands = None
        self.cv2 = None
        self.mp = None

        self.input_size = 640
        self.conf_threshold = 0.38
        self.nms_threshold = 0.45
        self.hand_overlap_threshold = 0.15
        self.alert_cooldown = 1.8
        self.inference_stride = 2
        self.last_alert_time = 0.0
        self.alert_latched = False
        self.no_knife_counter = 0
        self.alert_reset_frames = 10
        self.frame_counter = 0
        self.cached_detections = []

        # COCO IDs: knife=43, banana=46, apple=47, orange=49, cell phone=67
        self.target_class_ids = {43, 46, 47, 49, 67}
        self.target_keywords = {
            "knife",
            "faca",
            "canivete",
            "cuchillo",
            "blade",
            "kitchen knife",
            "banana",
            "apple",
            "maca",
            "orange",
            "laranja",
            "cell phone",
            "cellphone",
            "mobile phone",
            "smartphone",
            "telefone",
        }
        self.class_names = self._load_labels()
        self._init_detector()

    def _normalize(self, text: str) -> str:
        t = (text or "").strip().lower()
        t = unicodedata.normalize("NFD", t)
        t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
        t = t.replace("_", " ").replace("-", " ")
        t = re.sub(r"\s+", " ", t).strip()
        return t

    def _load_labels(self):
        labels_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "knife_labels.txt")
        if not os.path.exists(labels_file):
            return ["knife"]

        labels = []
        try:
            with open(labels_file, "r", encoding="utf-8") as f:
                for line in f:
                    name = line.strip()
                    if not name or name.startswith("#"):
                        continue
                    labels.append(name)
        except Exception:
            return ["knife"]

        return labels if labels else ["knife"]

    def _resolve_model_path(self):
        base = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.join(base, "models", "knife_detector.onnx"),
            os.path.join(base, "models", "knife_detector.pt"),
            os.path.join(base, "models", "yolov8n.pt"),
        ]
        for path in candidates:
            if os.path.exists(path):
                return path
        return None

    def _init_detector(self):
        if not core.dependencies.get("opencv") or not core.dependencies.get("mediapipe"):
            self.status_message = "Detector de objetos inativo: OpenCV/MediaPipe indisponiveis."
            return

        self.model_path = self._resolve_model_path()
        if not self.model_path:
            self.status_message = "Detector de objetos inativo: adicione models/knife_detector.onnx ou knife_detector.pt."
            return

        try:
            import cv2
            import mediapipe as mp
            self.cv2 = cv2
            self.mp = mp

            ext = os.path.splitext(self.model_path.lower())[1]
            if ext == ".onnx":
                self.net = cv2.dnn.readNetFromONNX(self.model_path)
                self.detector_backend = "onnx"
            elif ext == ".pt":
                # Evita erro de permissao no AppData\Roaming durante import do ultralytics.
                yolo_cfg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".ultralytics")
                os.makedirs(yolo_cfg_dir, exist_ok=True)
                os.environ.setdefault("YOLO_CONFIG_DIR", yolo_cfg_dir)
                from ultralytics import YOLO

                self.yolo_model = YOLO(self.model_path)
                self.detector_backend = "ultralytics"
            else:
                self.status_message = f"Detector de objetos inativo: formato nao suportado ({ext})"
                return

            self.hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=1,
                model_complexity=1,
                min_detection_confidence=0.6,
                min_tracking_confidence=0.55,
            )
            self.enabled = True
            self.status_message = f"Detector de objetos ativo ({self.detector_backend}): {os.path.basename(self.model_path)}"
        except Exception as e:
            self.enabled = False
            self.status_message = f"Detector de objetos inativo: erro ao carregar modelo ({e})"

    def _is_knife_label(self, label: str, class_id=None) -> bool:
        if class_id is not None and int(class_id) in self.target_class_ids:
            return True
        normalized = self._normalize(label)
        return any(keyword in normalized for keyword in self.target_keywords)

    def _friendly_object_name(self, label: str) -> str:
        normalized = self._normalize(label)
        if "banana" in normalized:
            return "banana"
        if "apple" in normalized or "maca" in normalized:
            return "maca"
        if "orange" in normalized or "laranja" in normalized:
            return "laranja"
        if (
            "cell phone" in normalized
            or "cellphone" in normalized
            or "mobile phone" in normalized
            or "smartphone" in normalized
            or "telefone" in normalized
        ):
            return "cell_phone"
        if any(keyword in normalized for keyword in ("knife", "faca", "canivete", "blade", "cuchillo")):
            return "faca"
        return (label or "objeto").strip() or "objeto"

    def _class_name(self, class_id: int) -> str:
        if 0 <= class_id < len(self.class_names):
            return self.class_names[class_id]
        return f"class_{class_id}"

    def _extract_class_conf(self, row):
        if len(row) == 5:
            return 0, float(row[4])

        scores_from_4 = row[4:]
        cls_4 = int(np.argmax(scores_from_4)) if len(scores_from_4) > 0 else 0
        conf_4 = float(scores_from_4[cls_4]) if len(scores_from_4) > 0 else 0.0

        scores_from_5 = row[5:] if len(row) > 5 else []
        cls_5 = int(np.argmax(scores_from_5)) if len(scores_from_5) > 0 else 0
        conf_5 = float(row[4] * scores_from_5[cls_5]) if len(scores_from_5) > 0 else -1.0

        if conf_5 > conf_4:
            return cls_5, conf_5
        return cls_4, conf_4

    def _scale_xywh_box(self, cx, cy, w, h, frame_width, frame_height):
        max_val = max(abs(cx), abs(cy), abs(w), abs(h))
        if max_val <= 2.0:
            cx *= frame_width
            cy *= frame_height
            w *= frame_width
            h *= frame_height
        else:
            sx = frame_width / float(self.input_size)
            sy = frame_height / float(self.input_size)
            cx *= sx
            cy *= sy
            w *= sx
            h *= sy

        x1 = int(max(0, cx - (w / 2.0)))
        y1 = int(max(0, cy - (h / 2.0)))
        x2 = int(min(frame_width - 1, cx + (w / 2.0)))
        y2 = int(min(frame_height - 1, cy + (h / 2.0)))
        return x1, y1, x2, y2

    def _scale_xyxy_box(self, x1, y1, x2, y2, frame_width, frame_height):
        max_val = max(abs(x1), abs(y1), abs(x2), abs(y2))
        if max_val <= 2.0:
            x1 *= frame_width
            y1 *= frame_height
            x2 *= frame_width
            y2 *= frame_height
        else:
            sx = frame_width / float(self.input_size)
            sy = frame_height / float(self.input_size)
            x1 *= sx
            y1 *= sy
            x2 *= sx
            y2 *= sy

        x1 = int(max(0, min(frame_width - 1, x1)))
        y1 = int(max(0, min(frame_height - 1, y1)))
        x2 = int(max(0, min(frame_width - 1, x2)))
        y2 = int(max(0, min(frame_height - 1, y2)))

        if x2 < x1:
            x1, x2 = x2, x1
        if y2 < y1:
            y1, y2 = y2, y1
        return x1, y1, x2, y2

    def _parse_onnx_output(self, outputs, frame_width, frame_height):
        if isinstance(outputs, (tuple, list)):
            if len(outputs) == 0:
                return []
            out = max(outputs, key=lambda arr: np.array(arr).size)
        else:
            out = outputs

        pred = np.array(out)
        pred = np.squeeze(pred)

        if pred.ndim == 1:
            return []
        if pred.ndim == 3:
            if pred.shape[0] == 1:
                pred = pred[0]
            else:
                pred = pred.reshape(-1, pred.shape[-1])
        if pred.ndim != 2:
            return []
        if pred.shape[0] < pred.shape[1] and pred.shape[0] <= 8:
            pred = pred.T

        boxes = []
        confidences = []
        labels = []
        class_ids = []

        for row in pred:
            if len(row) < 5:
                continue
            row = row.astype(float)

            if len(row) == 6:
                x1, y1, x2, y2, conf, class_raw = row.tolist()
                class_id = int(class_raw)
                conf = float(conf)
                label = self._class_name(class_id)
                if conf < self.conf_threshold or not self._is_knife_label(label, class_id):
                    continue
                x1, y1, x2, y2 = self._scale_xyxy_box(x1, y1, x2, y2, frame_width, frame_height)
            else:
                x, y, w, h = row[:4].tolist()
                class_id, conf = self._extract_class_conf(row)
                label = self._class_name(class_id)
                if conf < self.conf_threshold or not self._is_knife_label(label, class_id):
                    continue
                x1, y1, x2, y2 = self._scale_xywh_box(x, y, w, h, frame_width, frame_height)

            bw = max(1, x2 - x1)
            bh = max(1, y2 - y1)
            boxes.append([x1, y1, bw, bh])
            confidences.append(float(conf))
            labels.append(label)
            class_ids.append(int(class_id))

        if not boxes:
            return []

        idxs = self.cv2.dnn.NMSBoxes(boxes, confidences, self.conf_threshold, self.nms_threshold)
        if len(idxs) == 0:
            return []

        detections = []
        for idx in idxs:
            i = int(idx[0]) if isinstance(idx, (tuple, list, np.ndarray)) else int(idx)
            x, y, w, h = boxes[i]
            detections.append({
                "bbox": (int(x), int(y), int(x + w), int(y + h)),
                "confidence": float(confidences[i]),
                "label": labels[i],
                "class_id": int(class_ids[i]),
            })
        return detections

    def _detect_objects(self, frame):
        if self.detector_backend == "ultralytics":
            return self._detect_objects_with_ultralytics(frame)
        if self.net is None:
            return []
        blob = self.cv2.dnn.blobFromImage(
            frame,
            scalefactor=1.0 / 255.0,
            size=(self.input_size, self.input_size),
            swapRB=True,
            crop=False,
        )
        self.net.setInput(blob)
        outputs = self.net.forward()
        return self._parse_onnx_output(outputs, frame.shape[1], frame.shape[0])

    def _detect_objects_with_ultralytics(self, frame):
        if self.yolo_model is None:
            return []
        detections = []
        try:
            results = self.yolo_model.predict(
                source=frame,
                imgsz=self.input_size,
                conf=self.conf_threshold,
                iou=self.nms_threshold,
                verbose=False,
            )
        except Exception:
            return []

        if not results:
            return []
        result = results[0]
        boxes = getattr(result, "boxes", None)
        names = getattr(result, "names", {}) or {}
        if boxes is None:
            return []

        for item in boxes:
            try:
                class_id = int(item.cls[0]) if item.cls is not None else 0
                conf = float(item.conf[0]) if item.conf is not None else 0.0
                if conf < self.conf_threshold:
                    continue
                label = names.get(class_id, self._class_name(class_id))
                if not self._is_knife_label(label, class_id):
                    continue
                x1, y1, x2, y2 = [int(v) for v in item.xyxy[0].tolist()]
                detections.append({
                    "bbox": (x1, y1, x2, y2),
                    "confidence": conf,
                    "label": label,
                    "class_id": class_id,
                })
            except Exception:
                continue
        return detections

    def _detect_hand_bbox(self, frame):
        if self.hands is None:
            return None
        rgb = self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2RGB)
        results = self.hands.process(rgb)
        if not results.multi_hand_landmarks:
            return None

        lm = results.multi_hand_landmarks[0]
        xs = [pt.x for pt in lm.landmark]
        ys = [pt.y for pt in lm.landmark]
        if not xs or not ys:
            return None

        h, w = frame.shape[:2]
        margin = 0.08
        x1 = int(max(0.0, min(xs) - margin) * w)
        y1 = int(max(0.0, min(ys) - margin) * h)
        x2 = int(min(1.0, max(xs) + margin) * w)
        y2 = int(min(1.0, max(ys) + margin) * h)
        if x2 <= x1 or y2 <= y1:
            return None
        return (x1, y1, x2, y2)

    def _overlap_ratio(self, knife_box, hand_box):
        kx1, ky1, kx2, ky2 = knife_box
        hx1, hy1, hx2, hy2 = hand_box

        ix1 = max(kx1, hx1)
        iy1 = max(ky1, hy1)
        ix2 = min(kx2, hx2)
        iy2 = min(ky2, hy2)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0

        inter = (ix2 - ix1) * (iy2 - iy1)
        object_area = max(1, (kx2 - kx1) * (ky2 - ky1))
        return inter / float(object_area)

    def process_frame(self, frame, log_callback=None, alert_callback=None):
        if not self.enabled:
            return frame

        self.frame_counter += 1
        if self.frame_counter % self.inference_stride == 0:
            try:
                self.cached_detections = self._detect_objects(frame)
            except Exception:
                self.cached_detections = []

        hand_box = self._detect_hand_bbox(frame)
        if hand_box:
            hx1, hy1, hx2, hy2 = hand_box
            self.cv2.rectangle(frame, (hx1, hy1), (hx2, hy2), (255, 180, 0), 1)

        object_in_hand = False
        object_detected = False
        alert_label = "objeto"
        for det in self.cached_detections:
            object_detected = True
            x1, y1, x2, y2 = det["bbox"]
            conf = det.get("confidence", 0.0)
            label = det.get("label", "objeto")
            friendly = self._friendly_object_name(label)
            if friendly == "faca":
                box_color = (0, 0, 255)
            elif friendly == "banana":
                box_color = (0, 255, 255)
            elif friendly == "laranja":
                box_color = (0, 165, 255)
            elif friendly == "cell_phone":
                box_color = (255, 180, 0)
            else:
                box_color = (0, 200, 0)
            self.cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
            self.cv2.putText(
                frame,
                f"{label} {conf:.2f}",
                (x1, max(18, y1 - 6)),
                self.cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                box_color,
                2,
            )
            if hand_box and self._overlap_ratio(det["bbox"], hand_box) >= self.hand_overlap_threshold:
                object_in_hand = True
                alert_label = friendly
            elif alert_label == "objeto":
                alert_label = friendly

        danger_detected = object_in_hand or object_detected
        if danger_detected:
            self.no_knife_counter = 0
            self.cv2.putText(
                frame,
                f"ALERTA: {alert_label.upper()} DETECTADO",
                (10, 120),
                self.cv2.FONT_HERSHEY_SIMPLEX,
                0.85,
                (0, 0, 255),
                2,
            )
            now = time.time()
            if (not self.alert_latched) and ((now - self.last_alert_time) > self.alert_cooldown):
                if log_callback:
                    if object_in_hand:
                        log_callback(f"!! ALERTA: {alert_label} detectado na mao.")
                    else:
                        log_callback(f"!! ALERTA: {alert_label} detectado.")
                if alert_callback:
                    try:
                        alert_callback(alert_label, object_in_hand)
                    except Exception:
                        pass
                self.last_alert_time = now
                self.alert_latched = True
        else:
            self.no_knife_counter += 1
            if self.no_knife_counter >= self.alert_reset_frames:
                self.alert_latched = False

        return frame


class KassandraQt(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kassandra - PySide6")
        self.resize(1200, 820)

        self.deadeyes_running = False
        self.deadeyes_stop = threading.Event()
        self.deadeyes_thread = None
        self.gesture_thread = None
        self._last_camera_idx = 0
        self.night_mode_deadeyes_enabled = True
        self.current_user_name = ""
        self.current_user_email = ""

        core.create_users_table()
        core.ensure_face_column()

        self.signals = UiSignals()
        self.signals.log.connect(self._append_log)
        self.signals.recognized.connect(self._set_recognized)
        self.signals.response.connect(self._set_response)
        self.signals.video.connect(self._set_video)
        self.signals.deadeyes_video.connect(self._set_deadeyes_video)

        self._build_ui()
        self._apply_theme()

    def _build_ui(self):
        root = QtWidgets.QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QtWidgets.QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Stack principal: tela inicial de auth e tela principal do sistema.
        self.entry_stack = QtWidgets.QStackedWidget()
        self.entry_stack.setObjectName("EntryStack")
        root_layout.addWidget(self.entry_stack)

        self.entry_auth = QtWidgets.QWidget()
        self.entry_app = QtWidgets.QWidget()
        self.entry_stack.addWidget(self.entry_auth)
        self.entry_stack.addWidget(self.entry_app)

        # ------- Tela inicial (Login/Cadastro) -------
        self._build_initial_auth_page()

        # ------- Tela principal do sistema -------
        app_layout = QtWidgets.QHBoxLayout(self.entry_app)
        app_layout.setContentsMargins(14, 14, 14, 14)
        app_layout.setSpacing(14)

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
        self.nav_deadeyes = self._make_nav_button("Dead Eyes", "DEADEYES")
        self.nav_users = self._make_nav_button("Usuarios", "USERS")
        self.nav_chat = self._make_nav_button("Chat", "CHAT")
        self.nav_admin = self._make_nav_button("Admin", "ADMIN")
        sidebar_layout.addWidget(self.nav_voice)
        sidebar_layout.addWidget(self.nav_gestures)
        sidebar_layout.addWidget(self.nav_deadeyes)
        sidebar_layout.addWidget(self.nav_users)
        sidebar_layout.addWidget(self.nav_chat)
        sidebar_layout.addWidget(self.nav_admin)
        sidebar_layout.addStretch(1)

        self.pages = QtWidgets.QStackedWidget()
        self.pages.setObjectName("Pages")
        self.page_voice = QtWidgets.QWidget()
        self.page_gestures = QtWidgets.QWidget()
        self.page_deadeyes = QtWidgets.QWidget()
        self.page_users = QtWidgets.QWidget()
        self.page_admin = QtWidgets.QWidget()
        self.page_chat = QtWidgets.QWidget()
        self.pages.addWidget(self.page_voice)
        self.pages.addWidget(self.page_gestures)
        self.pages.addWidget(self.page_deadeyes)
        self.pages.addWidget(self.page_users)
        self.pages.addWidget(self.page_chat)
        self.pages.addWidget(self.page_admin)

        self.content_shell = QtWidgets.QFrame()
        self.content_shell.setObjectName("ContentShell")
        content_layout = QtWidgets.QVBoxLayout(self.content_shell)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(8)

        self.account_bar = QtWidgets.QFrame()
        self.account_bar.setObjectName("AccountBar")
        account_layout = QtWidgets.QHBoxLayout(self.account_bar)
        account_layout.setContentsMargins(8, 6, 8, 6)
        account_layout.setSpacing(8)
        account_layout.addStretch(1)

        self.account_name_label = QtWidgets.QLabel("Conta")
        self.account_name_label.setObjectName("MutedText")
        self.account_button = QtWidgets.QToolButton()
        self.account_button.setObjectName("AccountButton")
        self.account_button.setText("Conta")
        self.account_button.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        icon = QtGui.QIcon.fromTheme("user-identity")
        if icon.isNull():
            icon = self.style().standardIcon(QtWidgets.QStyle.SP_FileIcon)
        self.account_button.setIcon(icon)
        self.account_button.clicked.connect(self._show_account_menu)
        account_layout.addWidget(self.account_name_label)
        account_layout.addWidget(self.account_button)

        content_layout.addWidget(self.account_bar)
        content_layout.addWidget(self.pages, 1)

        app_layout.addWidget(self.sidebar)
        app_layout.addWidget(self.content_shell, 1)

        self._build_voice_tab()
        self._build_gestures_tab()
        self._build_deadeyes_tab()
        self._build_users_tab()
        self._build_chat_tab()
        self._build_admin_tab()

        self._set_active_page(0)
        self.entry_stack.setCurrentWidget(self.entry_auth)

    def _build_initial_auth_page(self):
        layout = QtWidgets.QVBoxLayout(self.entry_auth)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)
        layout.addStretch(1)

        center_row = QtWidgets.QHBoxLayout()
        center_row.addStretch(1)

        card = QtWidgets.QFrame()
        card.setObjectName("Panel")
        card.setMaximumWidth(460)
        card_layout = QtWidgets.QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(10)

        title = QtWidgets.QLabel("Entrar no Sistema")
        title.setObjectName("SectionTitle")
        subtitle = QtWidgets.QLabel("Login ou cadastro obrigatorio para acessar as abas.")
        subtitle.setObjectName("MutedText")
        subtitle.setWordWrap(True)
        card_layout.addWidget(title)
        card_layout.addWidget(subtitle)

        name_label = QtWidgets.QLabel("Nome")
        name_label.setObjectName("SectionTitle")
        self.auth_name_entry = QtWidgets.QLineEdit()
        self.auth_name_entry.setPlaceholderText("Nome completo (para cadastro)")
        card_layout.addWidget(name_label)
        card_layout.addWidget(self.auth_name_entry)

        email_label = QtWidgets.QLabel("Email")
        email_label.setObjectName("SectionTitle")
        self.auth_email_entry = QtWidgets.QLineEdit()
        self.auth_email_entry.setPlaceholderText("email@dominio.com")
        card_layout.addWidget(email_label)
        card_layout.addWidget(self.auth_email_entry)

        pass_label = QtWidgets.QLabel("Senha")
        pass_label.setObjectName("SectionTitle")
        self.auth_pass_entry = QtWidgets.QLineEdit()
        self.auth_pass_entry.setEchoMode(QtWidgets.QLineEdit.Password)
        self.auth_pass_entry.setPlaceholderText("Senha")
        card_layout.addWidget(pass_label)
        card_layout.addWidget(self.auth_pass_entry)

        row = QtWidgets.QHBoxLayout()
        self.btn_auth_register = QtWidgets.QPushButton("Cadastrar")
        self.btn_auth_login = QtWidgets.QPushButton("Entrar")
        self.btn_auth_register.setObjectName("PrimaryButton")
        self.btn_auth_login.setObjectName("InfoButton")
        row.addWidget(self.btn_auth_register)
        row.addWidget(self.btn_auth_login)
        card_layout.addLayout(row)

        face_row = QtWidgets.QHBoxLayout()
        self.btn_auth_register_face = QtWidgets.QPushButton("Cadastrar com Face")
        self.btn_auth_login_face = QtWidgets.QPushButton("Entrar com Face")
        self.btn_auth_register_face.setObjectName("PrimaryButton")
        self.btn_auth_login_face.setObjectName("InfoButton")
        face_row.addWidget(self.btn_auth_register_face)
        face_row.addWidget(self.btn_auth_login_face)
        card_layout.addLayout(face_row)

        self.auth_status = QtWidgets.QLabel("")
        self.auth_status.setObjectName("StatusBadge")
        card_layout.addWidget(self.auth_status)

        center_row.addWidget(card)
        center_row.addStretch(1)
        layout.addLayout(center_row)
        layout.addStretch(1)

        self.btn_auth_register.clicked.connect(self._auth_register_initial)
        self.btn_auth_login.clicked.connect(self._auth_login_initial)
        self.btn_auth_register_face.clicked.connect(self._auth_register_face_initial)
        self.btn_auth_login_face.clicked.connect(self._auth_login_face_initial)
        self.auth_pass_entry.returnPressed.connect(self._auth_login_initial)

    def _enter_system(self, name: str):
        if hasattr(self, "user_status"):
            self.user_status.setText(f"Bem-vindo, {name}!")
        if hasattr(self, "name_entry"):
            self.name_entry.setText(name)
        if hasattr(self, "email_entry"):
            self.email_entry.setText(self.auth_email_entry.text().strip())
        if hasattr(self, "pass_entry"):
            self.pass_entry.clear()

        self.auth_status.setText("")
        self.auth_pass_entry.clear()
        self._set_account_identity(name, self.auth_email_entry.text().strip())
        self.entry_stack.setCurrentWidget(self.entry_app)
        self._set_active_page(0)
        threading.Thread(target=core.speak_text, args=(f"OlÃ¡, estou ao seu dispor {name}.",), daemon=True).start()

    def _auth_register_initial(self):
        name = self.auth_name_entry.text().strip()
        email = self.auth_email_entry.text().strip()
        password = self.auth_pass_entry.text().strip()
        if not name or not email or not password:
            self.auth_status.setText("Preencha nome, email e senha.")
            return
        ok = core.register_user(name, email, password)
        if not ok:
            self.auth_status.setText("Email ja cadastrado. Use Entrar.")
            return
        self.auth_status.setText("Cadastro realizado. Entrando...")
        self._enter_system(name)

    def _auth_login_initial(self):
        email = self.auth_email_entry.text().strip()
        password = self.auth_pass_entry.text().strip()
        if not email or not password:
            self.auth_status.setText("Informe email e senha.")
            return
        name = core.login_user(email, password)
        if not name:
            self.auth_status.setText("Email ou senha incorretos.")
            return
        self._enter_system(name)

    def _auth_register_face_initial(self):
        name = self.auth_name_entry.text().strip()
        email = self.auth_email_entry.text().strip()
        password = self.auth_pass_entry.text().strip()
        if not name or not email or not password:
            self.auth_status.setText("Preencha nome, email e senha para cadastrar com face.")
            return
        if not core.dependencies.get("face_recognition") or not core.dependencies.get("opencv"):
            self.auth_status.setText("face_recognition ou OpenCV nao instalado.")
            return

        self.auth_status.setText("Olhe para a camera para cadastrar a face...")
        dialog = FaceScanDialog("Cadastro Facial", self)
        dialog.show()

        def on_frame(frame, boxes):
            import cv2
            frame_draw = self._enhance_low_light(frame.copy())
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
                self.auth_status.setText("Nao foi possivel capturar o rosto.")
                return
            ok = core.register_user(name, email, password)
            if not ok:
                self.auth_status.setText("Email ja cadastrado. Use Entrar.")
                return
            core.update_user_face(email, enc)
            self.auth_status.setText("Cadastro facial concluido. Entrando...")
            self._enter_system(name)

        threading.Thread(target=worker, daemon=True).start()

    def _auth_login_face_initial(self):
        if not core.dependencies.get("face_recognition") or not core.dependencies.get("opencv"):
            self.auth_status.setText("face_recognition ou OpenCV nao instalado.")
            return

        self.auth_status.setText("Olhe para a camera para login facial...")
        dialog = FaceScanDialog("Login Facial", self)
        dialog.show()

        def on_frame(frame, boxes):
            import cv2
            frame_draw = self._enhance_low_light(frame.copy())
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
                self.auth_status.setText("Nao foi possivel capturar o rosto.")
                return
            users = core.get_users_with_face()
            if not users:
                self.auth_status.setText("Nenhum usuario com face cadastrada.")
                return
            known_encs = [u[2] for u in users]
            distances = core.face_recognition.face_distance(known_encs, enc)
            best_idx = int(core.np.argmin(distances))
            best_dist = float(distances[best_idx])
            if best_dist <= core.FACE_MATCH_THRESHOLD:
                name = users[best_idx][0]
                email = users[best_idx][1]
                self.auth_email_entry.setText(email)
                self.auth_status.setText("Login facial OK. Entrando...")
                self._enter_system(name)
            else:
                self.auth_status.setText(f"Rosto nao reconhecido. Distancia: {best_dist:.2f}")

        threading.Thread(target=worker, daemon=True).start()

    def _set_account_identity(self, name: str, email: str = ""):
        self.current_user_name = (name or "").strip()
        self.current_user_email = (email or "").strip()
        display = self.current_user_name if self.current_user_name else "Conta"
        if hasattr(self, "account_name_label"):
            self.account_name_label.setText(display)
        if hasattr(self, "account_button"):
            self.account_button.setText("Conta")

    def _logout_to_auth(self):
        try:
            if core.state.gesture_running:
                self._stop_gestures(wait=True)
            if self.deadeyes_running:
                self._stop_deadeyes(wait=True)
            if core.state.voice_running:
                self._stop_voice()
        except Exception:
            pass

        self.current_user_name = ""
        self.current_user_email = ""
        if hasattr(self, "account_name_label"):
            self.account_name_label.setText("Conta")
        self.auth_pass_entry.clear()
        self.auth_status.setText("")
        self.entry_stack.setCurrentWidget(self.entry_auth)

    def _show_account_menu(self):
        menu = QtWidgets.QMenu(self)
        act_profile = menu.addAction("Minha conta")
        act_logout = menu.addAction("Sair")
        chosen = menu.exec(self.account_button.mapToGlobal(QtCore.QPoint(0, self.account_button.height())))
        if chosen == act_profile:
            self._set_active_page(3)
        elif chosen == act_logout:
            self._logout_to_auth()

    def _apply_theme(self):
        # Blue/black/white palette
        self.setStyleSheet("""
            QWidget {
                background: #0b1220;
                color: #e5e7eb;
                font-family: "Segoe UI";
                font-size: 12px;
            }
            #Root {
                background: #0b1220;
            }
            #Pages {
                background: transparent;
            }
            #Sidebar {
                background: #0f172a;
                border: 1px solid #1f2a44;
                border-radius: 12px;
            }
            #ContentShell {
                background: transparent;
            }
            #AccountBar {
                background: #0f172a;
                border: 1px solid #1f2a44;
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
                font-weight: 600;
            }
            QPushButton:hover {
                background: #2563eb;
            }
            QPushButton:pressed {
                background: #1d4ed8;
            }
            QPushButton#PrimaryButton {
                background: #2563eb;
                border: 1px solid #3b82f6;
            }
            QPushButton#PrimaryButton:hover {
                background: #3b82f6;
            }
            QPushButton#DangerButton {
                background: #7f1d1d;
                border: 1px solid #b91c1c;
            }
            QPushButton#DangerButton:hover {
                background: #991b1b;
            }
            QPushButton#InfoButton {
                background: #0f766e;
                border: 1px solid #14b8a6;
            }
            QPushButton#InfoButton:hover {
                background: #0d9488;
            }
            QPushButton#NavActive {
                background: #3b82f6;
                border: 1px solid #60a5fa;
            }
            QToolButton#AccountButton {
                background: #1e293b;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 6px 10px;
                color: #e5e7eb;
                font-weight: 600;
            }
            QToolButton#AccountButton:hover {
                background: #334155;
            }
            QLineEdit, QTextEdit {
                background: #0f172a;
                border: 1px solid #1f2a44;
                border-radius: 6px;
                padding: 6px;
            }
            QTextBrowser {
                background: #0f172a;
                border: 1px solid #1f2a44;
                border-radius: 10px;
                padding: 8px;
            }
            QLineEdit:focus, QTextEdit:focus {
                border: 1px solid #3b82f6;
            }
            QLabel#SectionTitle {
                font-size: 13px;
                font-weight: 700;
                color: #ffffff;
            }
            QLabel#MutedText {
                color: #93a3c1;
                font-size: 11px;
            }
            QLabel#BodyText {
                color: #dbeafe;
                background: #111827;
                border: 1px solid #1f2a44;
                border-radius: 8px;
                padding: 8px 10px;
            }
            QLabel#StatusBadge {
                background: #1e293b;
                border: 1px solid #334155;
                padding: 4px 8px;
                border-radius: 999px;
                font-weight: 600;
            }
            QFrame#Panel {
                background: #0f172a;
                border: 1px solid #1f2a44;
                border-radius: 12px;
            }
            QLabel#VideoLabel {
                background: #020617;
                border: 1px solid #1f2a44;
                border-radius: 10px;
                color: #cbd5e1;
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

    def _make_panel(self, title=None, subtitle=None):
        panel = QtWidgets.QFrame()
        panel.setObjectName("Panel")
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        if title:
            title_lbl = QtWidgets.QLabel(title)
            title_lbl.setObjectName("SectionTitle")
            layout.addWidget(title_lbl)
        if subtitle:
            sub_lbl = QtWidgets.QLabel(subtitle)
            sub_lbl.setObjectName("MutedText")
            sub_lbl.setWordWrap(True)
            layout.addWidget(sub_lbl)
        return panel, layout

    def _make_nav_button(self, text, key):
        btn = QtWidgets.QPushButton(text)
        btn.setCheckable(True)
        btn.clicked.connect(lambda: self._nav_clicked(key))
        return btn

    def _nav_clicked(self, key):
        mapping = {
            "VOICE": 0,
            "GESTURES": 1,
            "DEADEYES": 2,
            "USERS": 3,
            "CHAT": 4,
            "ADMIN": 5
        }
        self._set_active_page(mapping[key])

    def _set_active_page(self, idx):
        self.pages.setCurrentIndex(idx)
        for i, btn in enumerate([self.nav_voice, self.nav_gestures, self.nav_deadeyes, self.nav_users, self.nav_chat, self.nav_admin]):
            btn.setChecked(i == idx)
            btn.setObjectName("NavActive" if i == idx else "")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _build_voice_tab(self):
        layout = QtWidgets.QVBoxLayout(self.page_voice)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        ctrl_panel, ctrl_layout = self._make_panel("Controle de Voz", "Comandos de audio e status em tempo real.")
        btn_row = QtWidgets.QHBoxLayout()
        self.btn_voice_start = QtWidgets.QPushButton("Iniciar Fala")
        self.btn_voice_stop = QtWidgets.QPushButton("Parar Fala")
        self.btn_voice_listen = QtWidgets.QPushButton("Ouvir Agora")
        self.btn_voice_start.setObjectName("PrimaryButton")
        self.btn_voice_stop.setObjectName("DangerButton")
        self.btn_voice_listen.setObjectName("InfoButton")
        self.voice_status = QtWidgets.QLabel("Parado")
        self.voice_status.setObjectName("StatusBadge")
        btn_row.addWidget(self.btn_voice_start)
        btn_row.addWidget(self.btn_voice_stop)
        btn_row.addWidget(self.btn_voice_listen)
        btn_row.addStretch(1)
        btn_row.addWidget(self.voice_status)
        ctrl_layout.addLayout(btn_row)
        layout.addWidget(ctrl_panel)

        self.avatar = AvatarWidget()
        avatar_panel, avatar_layout = self._make_panel("Avatar")
        avatar_layout.addWidget(self.avatar, 1)
        layout.addWidget(avatar_panel, 1)

        self.recognized_label = QtWidgets.QLabel("-")
        self.response_label = QtWidgets.QLabel("-")
        self.recognized_label.setWordWrap(True)
        self.response_label.setWordWrap(True)
        self.recognized_label.setObjectName("BodyText")
        self.response_label.setObjectName("BodyText")

        cards_row = QtWidgets.QHBoxLayout()
        rec_panel, rec_layout = self._make_panel("Texto Reconhecido")
        rec_layout.addWidget(self.recognized_label)
        rsp_panel, rsp_layout = self._make_panel("Resposta")
        rsp_layout.addWidget(self.response_label)
        cards_row.addWidget(rec_panel, 1)
        cards_row.addWidget(rsp_panel, 1)
        layout.addLayout(cards_row)

        self.voice_log = QtWidgets.QTextEdit()
        self.voice_log.setReadOnly(True)
        self.voice_log.setFixedHeight(120)
        log_panel, log_layout = self._make_panel("Log do Sistema")
        log_layout.addWidget(self.voice_log)
        layout.addWidget(log_panel)

        self.btn_voice_start.clicked.connect(self._start_voice)
        self.btn_voice_stop.clicked.connect(self._stop_voice)
        self.btn_voice_listen.clicked.connect(self._listen_now)

    def _build_gestures_tab(self):
        layout = QtWidgets.QHBoxLayout(self.page_gestures)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        left_panel, left_layout = self._make_panel("Camera", "Controle da interface por gestos.")
        self.video_label = QtWidgets.QLabel("Clique em Iniciar Gestos")
        self.video_label.setObjectName("VideoLabel")
        self.video_label.setAlignment(QtCore.Qt.AlignCenter)
        self.video_label.setMinimumSize(640, 480)
        left_layout.addWidget(self.video_label, 1)

        right_panel, controls = self._make_panel("Controles")
        self.btn_gesture_start = QtWidgets.QPushButton("Iniciar Gestos")
        self.btn_gesture_stop = QtWidgets.QPushButton("Parar Gestos")
        self.btn_gesture_voice = QtWidgets.QPushButton("Ativar Voz")
        self.btn_gesture_start.setObjectName("PrimaryButton")
        self.btn_gesture_stop.setObjectName("DangerButton")
        self.btn_gesture_voice.setObjectName("InfoButton")
        self.gesture_status = QtWidgets.QLabel("Parado")
        self.gesture_status.setObjectName("StatusBadge")
        controls.addWidget(self.btn_gesture_start)
        controls.addWidget(self.btn_gesture_stop)
        controls.addWidget(self.btn_gesture_voice)
        controls.addWidget(self.gesture_status)
        tips = QtWidgets.QLabel("Indicador move cursor | Pinca ativa voz | Paz tira screenshot | Punho alterna scroll")
        tips.setWordWrap(True)
        tips.setObjectName("MutedText")
        controls.addWidget(tips)
        controls.addStretch(1)

        layout.addWidget(left_panel, 1)
        layout.addWidget(right_panel)

        self.btn_gesture_start.clicked.connect(self._start_gestures)
        self.btn_gesture_stop.clicked.connect(self._stop_gestures)
        self.btn_gesture_voice.clicked.connect(self._trigger_voice)

    def _build_deadeyes_tab(self):
        layout = QtWidgets.QHBoxLayout(self.page_deadeyes)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        left_panel, left_layout = self._make_panel("Dead Eyes", "Reconhecimento de objetos em tempo real.")
        self.deadeyes_video_label = QtWidgets.QLabel("Clique em Iniciar Dead Eyes")
        self.deadeyes_video_label.setObjectName("VideoLabel")
        self.deadeyes_video_label.setAlignment(QtCore.Qt.AlignCenter)
        self.deadeyes_video_label.setMinimumSize(640, 480)
        left_layout.addWidget(self.deadeyes_video_label, 1)

        right_panel, controls = self._make_panel("Controles")
        self.btn_deadeyes_start = QtWidgets.QPushButton("Iniciar Dead Eyes")
        self.btn_deadeyes_stop = QtWidgets.QPushButton("Parar Dead Eyes")
        self.btn_deadeyes_start.setObjectName("PrimaryButton")
        self.btn_deadeyes_stop.setObjectName("DangerButton")
        self.deadeyes_status = QtWidgets.QLabel("Parado")
        self.deadeyes_status.setObjectName("StatusBadge")
        self.chk_deadeyes_night = QtWidgets.QCheckBox("Modo noturno (baixa luz)")
        self.chk_deadeyes_night.setChecked(self.night_mode_deadeyes_enabled)
        deadeyes_info = QtWidgets.QLabel(
            "Modelos aceitos: models/knife_detector.onnx, models/knife_detector.pt ou models/yolov8n.pt"
        )
        deadeyes_info.setWordWrap(True)
        deadeyes_info.setObjectName("MutedText")
        controls.addWidget(self.btn_deadeyes_start)
        controls.addWidget(self.btn_deadeyes_stop)
        controls.addWidget(self.deadeyes_status)
        controls.addWidget(self.chk_deadeyes_night)
        controls.addWidget(deadeyes_info)
        controls.addStretch(1)

        layout.addWidget(left_panel, 1)
        layout.addWidget(right_panel)

        self.btn_deadeyes_start.clicked.connect(self._start_deadeyes)
        self.btn_deadeyes_stop.clicked.connect(self._stop_deadeyes)
        self.chk_deadeyes_night.toggled.connect(lambda checked: self._set_night_mode("deadeyes", checked))

    def _build_users_tab(self):
        layout = QtWidgets.QVBoxLayout(self.page_users)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        panel, form_layout = self._make_panel("Cadastro e Login", "Preencha os campos e escolha a acao.")

        self.name_entry = QtWidgets.QLineEdit()
        self.email_entry = QtWidgets.QLineEdit()
        self.pass_entry = QtWidgets.QLineEdit()
        self.pass_entry.setEchoMode(QtWidgets.QLineEdit.Password)
        self.name_entry.setPlaceholderText("Nome completo")
        self.email_entry.setPlaceholderText("email@dominio.com")
        self.pass_entry.setPlaceholderText("Senha")

        label_name = QtWidgets.QLabel("Nome")
        label_name.setObjectName("SectionTitle")
        form_layout.addWidget(label_name)
        form_layout.addWidget(self.name_entry)
        label_email = QtWidgets.QLabel("Email")
        label_email.setObjectName("SectionTitle")
        form_layout.addWidget(label_email)
        form_layout.addWidget(self.email_entry)
        label_pass = QtWidgets.QLabel("Senha")
        label_pass.setObjectName("SectionTitle")
        form_layout.addWidget(label_pass)
        form_layout.addWidget(self.pass_entry)

        row = QtWidgets.QHBoxLayout()
        self.btn_register = QtWidgets.QPushButton("Cadastrar")
        self.btn_login = QtWidgets.QPushButton("Login")
        self.btn_register_face = QtWidgets.QPushButton("Cadastrar com Face")
        self.btn_login_face = QtWidgets.QPushButton("Login com Face")
        self.btn_register.setObjectName("PrimaryButton")
        self.btn_login.setObjectName("InfoButton")
        row.addWidget(self.btn_register)
        row.addWidget(self.btn_login)
        row.addWidget(self.btn_register_face)
        row.addWidget(self.btn_login_face)
        form_layout.addLayout(row)

        self.user_status = QtWidgets.QLabel("")
        self.user_status.setObjectName("StatusBadge")
        form_layout.addWidget(self.user_status)
        form_layout.addStretch(1)
        layout.addWidget(panel)

        self.btn_register.clicked.connect(self._user_register)
        self.btn_login.clicked.connect(self._user_login)
        self.btn_register_face.clicked.connect(self._user_register_face)
        self.btn_login_face.clicked.connect(self._user_login_face)

    def _build_chat_tab(self):
        layout = QtWidgets.QVBoxLayout(self.page_chat)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        header = QtWidgets.QFrame()
        header.setObjectName("ChatHeader")
        header_layout = QtWidgets.QHBoxLayout(header)
        header_layout.setContentsMargins(10, 6, 10, 6)
        header_layout.setSpacing(6)
        btn_menu = QtWidgets.QToolButton()
        btn_menu.setText("Menu")
        title = QtWidgets.QLabel("Chat com a IA")
        title.setObjectName("SectionTitle")
        btn_new = QtWidgets.QToolButton()
        btn_new.setText("Novo")
        btn_share = QtWidgets.QToolButton()
        btn_share.setText("Compartilhar")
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
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(10)

        panel, form_layout = self._make_panel("Admin", "Acesso restrito para listar e remover usuarios.")

        self.admin_user = QtWidgets.QLineEdit()
        self.admin_pass = QtWidgets.QLineEdit()
        self.admin_pass.setEchoMode(QtWidgets.QLineEdit.Password)
        self.admin_user.setPlaceholderText("Usuario admin")
        self.admin_pass.setPlaceholderText("Senha admin")
        label_admin = QtWidgets.QLabel("Usuario Admin")
        label_admin.setObjectName("SectionTitle")
        form_layout.addWidget(label_admin)
        form_layout.addWidget(self.admin_user)
        label_admin_pass = QtWidgets.QLabel("Senha Admin")
        label_admin_pass.setObjectName("SectionTitle")
        form_layout.addWidget(label_admin_pass)
        form_layout.addWidget(self.admin_pass)

        row = QtWidgets.QHBoxLayout()
        self.btn_admin_login = QtWidgets.QPushButton("Login Admin")
        self.btn_admin_list = QtWidgets.QPushButton("Ver Usuarios")
        self.btn_admin_login.setObjectName("PrimaryButton")
        self.btn_admin_list.setEnabled(False)
        row.addWidget(self.btn_admin_login)
        row.addWidget(self.btn_admin_list)
        form_layout.addLayout(row)

        label_delete = QtWidgets.QLabel("Email do usuario para excluir")
        label_delete.setObjectName("SectionTitle")
        form_layout.addWidget(label_delete)
        self.delete_email = QtWidgets.QLineEdit()
        self.delete_email.setPlaceholderText("email do usuario")
        form_layout.addWidget(self.delete_email)
        self.btn_admin_delete = QtWidgets.QPushButton("Excluir Usuario")
        self.btn_admin_delete.setObjectName("DangerButton")
        self.btn_admin_delete.setEnabled(False)
        form_layout.addWidget(self.btn_admin_delete)

        self.admin_status = QtWidgets.QLabel("")
        self.admin_status.setObjectName("StatusBadge")
        form_layout.addWidget(self.admin_status)
        form_layout.addStretch(1)
        layout.addWidget(panel)

        self.btn_admin_login.clicked.connect(self._admin_login)
        self.btn_admin_list.clicked.connect(self._list_users)
        self.btn_admin_delete.clicked.connect(self._delete_user)

    # ------- UI callbacks -------
    def _append_log(self, txt):
        # Basic level coloring
        color = "#e5e7eb"
        if "Erro" in txt or "âŒ" in txt or "erro" in txt.lower():
            color = "#f87171"
        elif "âœ…" in txt or "sucesso" in txt.lower():
            color = "#34d399"
        elif "ðŸŽ¤" in txt or "Gravando" in txt:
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
        self._append_chat("VocÃª", question, side="right")

        # Comandos locais no chat (ex.: "abra o youtube", "abra o google").
        action_response = core.handle_voice_action(question)
        if action_response:
            self._append_chat("IA", action_response, side="left")
            return

        # Prioriza Wikipedia para perguntas no chat.
        wiki_answer = core.fetch_wiki_answer(question)
        if wiki_answer:
            self._append_chat("IA", f"{wiki_answer} <span style='color:#93a3c1'>(Wikipedia)</span>", side="left")
            return

        if core.should_use_web_answer(question):
            self._append_chat(
                "IA",
                "Nao encontrei uma resposta direta na Wikipedia para essa pergunta. "
                "Tente reformular em poucas palavras-chave.",
                side="left",
            )
            return

        # Fallback local para mensagens conversacionais.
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
        pix = QtGui.QPixmap.fromImage(img)
        scaled = pix.scaled(
            self.video_label.size(),
            QtCore.Qt.KeepAspectRatio,
            QtCore.Qt.SmoothTransformation
        )
        self.video_label.setText("")
        self.video_label.setPixmap(scaled)

    def _set_deadeyes_video(self, img: QtGui.QImage):
        pix = QtGui.QPixmap.fromImage(img)
        scaled = pix.scaled(
            self.deadeyes_video_label.size(),
            QtCore.Qt.KeepAspectRatio,
            QtCore.Qt.SmoothTransformation
        )
        self.deadeyes_video_label.setText("")
        self.deadeyes_video_label.setPixmap(scaled)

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

    def _set_night_mode(self, target, enabled):
        enabled = bool(enabled)
        target = (target or "").lower().strip()
        if target == "deadeyes":
            self.night_mode_deadeyes_enabled = enabled
            self._ui_callback("log", f"Modo noturno do Dead Eyes {'ativo' if enabled else 'desativado'}.")
            return

    def _enhance_low_light(self, frame, profile="deadeyes"):
        try:
            import cv2

            profile = (profile or "").lower().strip()
            # Perfil forte para deteccao de objetos/face em baixa luz.
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
            l = clahe.apply(l)
            l = cv2.convertScaleAbs(l, alpha=1.18, beta=7)
            merged = cv2.merge((l, a, b))
            return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
        except Exception:
            return frame

    def _wait_thread(self, thread_obj, timeout=2.0):
        if thread_obj and thread_obj.is_alive():
            thread_obj.join(timeout)

    def _open_camera(self):
        import cv2

        indexes = [self._last_camera_idx] + [i for i in (0, 1, 2, 3) if i != self._last_camera_idx]
        backends = [None]
        if core.os.name == "nt":
            backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, None]

        for idx in indexes:
            for backend in backends:
                cap = None
                try:
                    cap = cv2.VideoCapture(idx, backend) if backend is not None else cv2.VideoCapture(idx)
                    if not cap or not cap.isOpened():
                        if cap:
                            cap.release()
                        continue

                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                    cap.set(cv2.CAP_PROP_FPS, 30)
                    try:
                        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    except Exception:
                        pass
                    try:
                        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
                    except Exception:
                        pass

                    opened = False
                    for _ in range(10):
                        ret, frame = cap.read()
                        if ret and frame is not None and frame.size > 0:
                            opened = True
                            break
                        time.sleep(0.03)

                    if opened:
                        self._last_camera_idx = idx
                        return cap, idx
                    cap.release()
                except Exception:
                    if cap:
                        cap.release()
                    continue
        return None, None

    def _start_voice(self):
        if core.state.voice_running:
            self._append_log("Sistema de fala jÃ¡ estÃ¡ em execuÃ§Ã£o.")
            return
        if not core.dependencies.get("vosk"):
            QtWidgets.QMessageBox.critical(self, "Erro", "VOSK nÃ£o instalado.")
            return
        if not core.dependencies.get("sounddevice"):
            QtWidgets.QMessageBox.critical(self, "Erro", "SoundDevice nÃ£o instalado.")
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
            self._append_log("Sistema de fala nÃ£o estÃ¡ rodando.")
            return
        core.state.voice_continuous = True
        core.state.voice_request.set()
        self._append_log("Escuta contÃ­nua ativada.")

    # ------- Gestures -------
    def _start_gestures(self):
        if core.state.gesture_running:
            return
        if self.deadeyes_running:
            self._append_log("Dead Eyes estava ativo. Parando para liberar a camera dos Gestos.")
            self._stop_deadeyes(wait=True)
        if not core.dependencies.get("opencv") or not core.dependencies.get("mediapipe"):
            QtWidgets.QMessageBox.critical(self, "Erro", "OpenCV/MediaPipe nao instalados.")
            return
        core.state.gesture_running = True
        core.state.gesture_stop.clear()
        self.video_label.setText("Iniciando camera...")
        self.gesture_thread = threading.Thread(target=self._gestures_loop, daemon=True)
        self.gesture_thread.start()
        self.gesture_status.setText("Executando")

    def _stop_gestures(self, wait=False):
        core.state.gesture_stop.set()
        core.state.gesture_running = False
        if wait:
            self._wait_thread(self.gesture_thread)
        self.gesture_thread = None
        self.video_label.setText("Clique em Iniciar Gestos")
        self.video_label.setPixmap(QtGui.QPixmap())
        self.gesture_status.setText("Parado")

    def _trigger_voice(self):
        try:
            core.state.gesture_to_voice.put_nowait("manual")
        except Exception:
            pass

    def _gestures_loop(self):
        import cv2
        cap, cam_idx = self._open_camera()
        if cap is None:
            self._ui_callback("log", "Erro ao abrir camera para Gestos.")
            core.state.gesture_running = False
            core.state.gesture_stop.set()
            self.gesture_status.setText("Erro Camera")
            return
        self._ui_callback("log", f"Gestos usando camera {cam_idx}.")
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
            core.state.gesture_running = False

    # ------- Dead Eyes -------
    def _start_deadeyes(self):
        if self.deadeyes_running:
            return
        if core.state.gesture_running:
            self._append_log("Gestos estava ativo. Parando para liberar a camera do Dead Eyes.")
            self._stop_gestures(wait=True)
        if not core.dependencies.get("opencv") or not core.dependencies.get("mediapipe"):
            QtWidgets.QMessageBox.critical(self, "Erro", "OpenCV/MediaPipe nao instalados.")
            return

        self.deadeyes_running = True
        self.deadeyes_stop.clear()
        self.deadeyes_video_label.setText("Iniciando camera...")
        self.deadeyes_thread = threading.Thread(target=self._deadeyes_loop, daemon=True)
        self.deadeyes_thread.start()
        self.deadeyes_status.setText("Executando")

    def _stop_deadeyes(self, wait=False):
        self.deadeyes_stop.set()
        self.deadeyes_running = False
        if wait:
            self._wait_thread(self.deadeyes_thread)
        self.deadeyes_thread = None
        self.deadeyes_video_label.setText("Clique em Iniciar Dead Eyes")
        self.deadeyes_video_label.setPixmap(QtGui.QPixmap())
        self.deadeyes_status.setText("Parado")

    def _deadeyes_loop(self):
        import cv2

        cap, cam_idx = self._open_camera()
        if cap is None:
            self._ui_callback("log", "Erro ao abrir camera para Dead Eyes.")
            self.deadeyes_stop.set()
            self.deadeyes_running = False
            self.deadeyes_status.setText("Erro Camera")
            return

        detector = KnifeInHandDetector()
        self._ui_callback("log", f"Dead Eyes usando camera {cam_idx}.")
        self._ui_callback("log", detector.status_message)

        def deadeyes_log(message):
            self._ui_callback("log", message)

        def deadeyes_alert(object_name="objeto", in_hand=False):
            # Fala de alerta quando objeto alvo e reconhecido.
            obj = (object_name or "").strip().lower()
            if obj == "faca":
                speech_text = "por que você esta com uma faca? e um objecto perigoso."
            elif obj == "banana":
                speech_text = "olha, uma banana!"
            elif obj == "maca":
                speech_text = "uma maçã, você está com fome?"
            elif obj == "laranja":
                speech_text = "uma laranja."
            elif obj == "cell_phone":
                speech_text = "seu telefone é muito bonito!"
            else:
                speech_text = f"atencao, {obj or 'objeto'} detectado."
            threading.Thread(
                target=core.speak_text,
                args=(speech_text,),
                daemon=True,
            ).start()

        try:
            while self.deadeyes_running and not self.deadeyes_stop.is_set():
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.02)
                    continue
                if self.night_mode_deadeyes_enabled:
                    frame = self._enhance_low_light(frame, profile="deadeyes")
                frame = detector.process_frame(
                    frame,
                    log_callback=deadeyes_log,
                    alert_callback=deadeyes_alert,
                )
                frame = cv2.resize(frame, (640, 480))
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = rgb.shape
                img = QtGui.QImage(rgb.data, w, h, ch * w, QtGui.QImage.Format_RGB888)
                self.signals.deadeyes_video.emit(img.copy())
                time.sleep(0.01)
        finally:
            cap.release()
            self.deadeyes_running = False
            self.deadeyes_thread = None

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
            self._set_account_identity(name, email)
            threading.Thread(target=core.speak_text, args=(f"OlÃ¡, estou ao seu dispor {name}.",), daemon=True).start()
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
            self.user_status.setText("face_recognition ou OpenCV nÃ£o instalado.")
            return

        dialog = FaceScanDialog("Cadastro Facial", self)
        dialog.show()

        def on_frame(frame, boxes):
            import cv2
            frame_draw = self._enhance_low_light(frame.copy())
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
            self.user_status.setText("face_recognition ou OpenCV nÃ£o instalado.")
            return

        dialog = FaceScanDialog("Login Facial", self)
        dialog.show()

        def on_frame(frame, boxes):
            import cv2
            frame_draw = self._enhance_low_light(frame.copy())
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
                email = users[best_idx][1]
                self.user_status.setText(f"Bem-vindo, {name}!")
                self._set_account_identity(name, email)
                threading.Thread(target=core.speak_text, args=(f"OlÃ¡, estou ao seu dispor {name}.",), daemon=True).start()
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

    def closeEvent(self, event):
        try:
            if core.state.gesture_running:
                self._stop_gestures(wait=True)
            if self.deadeyes_running:
                self._stop_deadeyes(wait=True)
            if core.state.voice_running:
                self._stop_voice()
        except Exception:
            pass
        event.accept()


def main():
    app = QtWidgets.QApplication(sys.argv)
    window = KassandraQt()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
