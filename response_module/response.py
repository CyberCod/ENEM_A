# Response Generation Module
import random

class ResponseGenerator:
    def generate_response(self, emotion_profile):
        responses = {
            'happy': ["I'm glad to see you're feeling happy!", "That's wonderful news!"],
            'sad': ["I'm sorry to hear that you're feeling sad.", "I'm here if you want to talk about it."],
            'angry': ["It seems like you're angry. Do you want to vent?", "Let's take a deep breath."],
            'neutral': ["How's everything going?"],
            'fear': ["It's okay to feel scared. Let's work through it."],
            'surprise': ["That's surprising! How are you feeling about it?"],
            'disgust': ["It seems like something's bothering you. Want to share?"]
        }
        primary_emotion = max(emotion_profile, key=emotion_profile.get)
        return random.choice(responses.get(primary_emotion, ["I'm here to listen."]))
