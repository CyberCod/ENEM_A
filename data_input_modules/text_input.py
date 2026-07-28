from transformers import AutoTokenizer, AutoModelForSequenceClassification
import torch.nn.functional as F
import logging  # Add logging for better tracking

class TextInput:
    def __init__(self):
        # Load the tokenizer and model for emotion analysis
        model_path = "models/distilbert_emotion/"  # Ensure this path points to the downloaded model files
        logging.info(f"Loading tokenizer and model from {model_path}")
        self.tokenizer = AutoTokenizer.from_pretrained(model_path)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_path)

        # Define the emotion labels (ensure these match the model's classification labels)
        self.emotion_labels = ['happy', 'sad', 'angry', 'neutral', 'fear', 'surprise', 'disgust']
        logging.info(f"Emotion labels: {self.emotion_labels}")

    def analyze_text_emotion(self, text):
        """
        Analyzes the emotion of the given text.
        """
        logging.info(f"Analyzing text emotion for input: '{text}'")
        try:
            # Removed clean_up_tokenization_spaces argument as it is no longer valid
            inputs = self.tokenizer(text, return_tensors="pt")
            outputs = self.model(**inputs)
            
            # Get the logits (model outputs)
            logits = outputs.logits
            probabilities = F.softmax(logits, dim=-1)

            # Map the predicted probabilities to their corresponding emotion labels
            emotion_scores = {label: float(prob) for label, prob in zip(self.emotion_labels, probabilities[0])}

            logging.info(f"Text emotion analysis result: {emotion_scores}")
            return emotion_scores

        except Exception as e:
            logging.error(f"Error analyzing text emotion: {e}")
            return {}
