import cv2
from fer.fer import FER
import torch
import logging  # Add logging for better tracking

class FacialInput:
    def __init__(self, camera_index=0):
        """
        Initialize the FacialInput class with an optional camera index.
        
        Args:
            camera_index (int): The index of the camera device to use. Default is 0.
        """
        self.camera_index = camera_index  # Store the camera device index
        self.detector = FER(mtcnn=True)  # Initialize the FER model with MTCNN face detection
        logging.info(f"Initialized FacialInput with camera index {self.camera_index}")

    def analyze_facial_expression(self, frame):
        """
        Analyzes facial expressions from a given video frame.

        Args:
            frame: The current frame from the video feed (image array).
        
        Returns:
            dict: Detected emotions and their confidence levels.
        """
        logging.info("Analyzing facial expressions from the current frame.")
        emotions = self.detector.detect_emotions(frame)
        if emotions:
            logging.info(f"Detected emotions: {emotions[0]['emotions']}")
            return emotions[0]['emotions']  # Return emotions from the first detected face
        else:
            logging.warning("No face detected in the frame.")
            return {}  # No face detected

    def run_webcam(self):
        """
        Captures video from the webcam and analyzes facial emotions in real-time.
        """
        logging.info("Starting webcam feed for facial emotion analysis.")
        cap = cv2.VideoCapture(self.camera_index)

        if not cap.isOpened():
            logging.error(f"Could not open camera with index {self.camera_index}")
            return

        while True:
            ret, frame = cap.read()
            if not ret:
                logging.error("Failed to capture frame from webcam.")
                break

            # Analyze facial expressions from the current frame
            emotions = self.analyze_facial_expression(frame)

            # Display the video feed with detected emotions (for visualization)
            logging.info(f"Displaying emotions on the webcam feed: {emotions}")
            cv2.imshow("Webcam Feed", frame)

            # Exit the webcam feed if 'q' is pressed
            if cv2.waitKey(1) & 0xFF == ord('q'):
                logging.info("Exiting webcam feed on 'q' press.")
                break

        cap.release()
        cv2.destroyAllWindows()
        logging.info("Webcam feed closed.")

    def load_model(self, model_path):
        """
        Load a facial recognition model from a given path.
        """
        logging.info(f"Loading facial recognition model from {model_path}.")
        state_dict = torch.load(model_path, map_location='cpu', weights_only=True)
        self.detector.load_state_dict(state_dict)
        logging.info("Model loaded successfully.")
