import cv2
import mediapipe as mp
import numpy as np
import pyautogui
from datetime import datetime

class GestureController:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            min_detection_confidence=0.7
        )
        self.mp_draw = mp.solutions.drawing_utils
        
    def detect_gestures(self, frame):
        # Converte BGR para RGB
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(frame_rgb)
        
        if results.multi_hand_landmarks:
            for hand_landmarks in results.multi_hand_landmarks:
                # Desenha os pontos da mão
                self.mp_draw.draw_landmarks(
                    frame, 
                    hand_landmarks, 
                    self.mp_hands.HAND_CONNECTIONS
                )
                
                # Detecta gestos específicos
                gesture = self.recognize_gesture(hand_landmarks)
                if gesture:
                    self.execute_command(gesture)
                    
        return frame
    
    def recognize_gesture(self, hand_landmarks):
        # Obtém as coordenadas dos dedos
        thumb_tip = hand_landmarks.landmark[4]
        index_tip = hand_landmarks.landmark[8]
        middle_tip = hand_landmarks.landmark[12]
        
        # Gesto de "paz" (V)
        if (index_tip.y < middle_tip.y and 
            abs(index_tip.x - middle_tip.x) > 0.1):
            return "peace"
            
        # Gesto de "ok" (polegar para cima)
        if thumb_tip.y < index_tip.y:
            return "thumbs_up"
            
        return None
        
    def execute_command(self, gesture):
        if gesture == "peace":
            # Tira uma foto
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
            pyautogui.screenshot(filename)
            print(f"📸 Screenshot salvo como {filename}")
            
        elif gesture == "thumbs_up":
            # Abre o navegador
            pyautogui.press('win')
            pyautogui.write('chrome')
            pyautogui.press('enter')
            print("🌐 Abrindo navegador...")

def main():
    print("🎥 Iniciando reconhecimento de gestos...")
    cap = cv2.VideoCapture(0)
    controller = GestureController()
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
            
        # Processa o frame
        frame = controller.detect_gestures(frame)
        
        # Mostra o frame
        cv2.imshow('Kassandra - Gestos', frame)
        
        # Sai com 'q'
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()