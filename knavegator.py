import cv2
import mediapipe as mp
import numpy as np
import pyautogui
from datetime import datetime
import math
import time

class GestureController:
    def __init__(self):
        # Inicialização do MediaPipe
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            min_detection_confidence=0.7
        )
        self.mp_draw = mp.solutions.drawing_utils
        
        # Configurações da tela e mouse
        self.screen_width, self.screen_height = pyautogui.size()
        self.prev_x, self.prev_y = 0, 0
        pyautogui.FAILSAFE = False
        
        # Controle de gestos
        self.scroll_mode = False
        self.drag_mode = False
        self.last_pinch = False
        self.last_gesture_time = time.time()
        
    def calculate_distance(self, p1, p2):
        """Calcula distância entre dois pontos"""
        return math.sqrt((p1.x - p2.x)**2 + (p1.y - p2.y)**2)
    
    def detect_gestures(self, frame):
        frame_height, frame_width, _ = frame.shape
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        frame = cv2.flip(frame, 1)  # Espelha horizontalmente
        results = self.hands.process(frame_rgb)
        
        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                # Desenha pontos da mão
                self.mp_draw.draw_landmarks(
                    frame, 
                    hand_landmarks, 
                    self.mp_hands.HAND_CONNECTIONS
                )
                
                # Pontos importantes da mão
                thumb_tip = hand_landmarks.landmark[4]
                index_tip = hand_landmarks.landmark[8]
                middle_tip = hand_landmarks.landmark[12]
                ring_tip = hand_landmarks.landmark[16]
                pinky_tip = hand_landmarks.landmark[20]
                
                # Controle do mouse (com dedo indicador)
                mouse_x = int(index_tip.x * self.screen_width)
                mouse_y = int(index_tip.y * self.screen_height)
                
                # Suavização do movimento
                smooth_x = int(0.5 * mouse_x + 0.5 * self.prev_x)
                smooth_y = int(0.5 * mouse_y + 0.5 * self.prev_y)
                
                # Gestos específicos
                pinch = self.calculate_distance(thumb_tip, index_tip) < 0.05
                peace = (index_tip.y < middle_tip.y and 
                        abs(index_tip.x - middle_tip.x) > 0.1)
                fist = all(finger.y > hand_landmarks.landmark[0].y 
                          for finger in [index_tip, middle_tip, ring_tip, pinky_tip])
                
                # Ações baseadas em gestos
                current_time = time.time()
                if current_time - self.last_gesture_time > 0.5:  # Evita ações muito rápidas
                    
                    # Pinça: clique ou arrasto
                    if pinch and not self.last_pinch:
                        if not self.drag_mode:
                            pyautogui.mouseDown()
                            self.drag_mode = True
                    elif not pinch and self.last_pinch:
                        if self.drag_mode:
                            pyautogui.mouseUp()
                            self.drag_mode = False
                        else:
                            pyautogui.click()
                    
                    # Paz (✌️): Screenshot
                    if peace:
                        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                        filename = f"screenshot_{timestamp}.png"
                        pyautogui.screenshot(filename)
                        cv2.putText(frame, "Screenshot!", (10, 30), 
                                  cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                        self.last_gesture_time = current_time
                    
                    # Punho fechado: Scroll mode
                    if fist:
                        self.scroll_mode = not self.scroll_mode
                        self.last_gesture_time = current_time
                
                # Atualiza estado do mouse
                if self.scroll_mode:
                    scroll_amount = (smooth_y - self.prev_y) // 10
                    if abs(scroll_amount) > 0:
                        pyautogui.scroll(-scroll_amount)
                    cv2.putText(frame, "Modo Scroll", (10, 60), 
                              cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                else:
                    pyautogui.moveTo(smooth_x, smooth_y)
                
                # Feedback visual
                cv2.circle(frame, 
                          (int((1-index_tip.x) * frame_width), 
                           int(index_tip.y * frame_height)), 
                          10, (0, 255, 0), -1)
                
                # Status na tela
                if self.drag_mode:
                    cv2.putText(frame, "Arrastando", (10, 90), 
                              cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 0, 0), 2)
                
                self.prev_x, self.prev_y = smooth_x, smooth_y
                self.last_pinch = pinch
        
        return frame

def main():
    print("🎥 Iniciando controle por gestos...")
    print("👆 Dedo indicador: Move o cursor")
    print("🤏 Pinça (indicador + polegar): Clique ou arraste")
    print("✌️ Paz: Screenshot")
    print("✊ Punho fechado: Alternar modo scroll")
    print("❌ Pressione 'q' para sair")
    
    cap = cv2.VideoCapture(0)
    controller = GestureController()
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame = controller.detect_gestures(frame)
        cv2.imshow('Kassandra - Controle por Gestos', frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()