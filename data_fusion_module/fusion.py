class MultiModalFusion:
    def fuse_emotions(self, text_emotions=None, voice_emotion=None, facial_emotions=None, biometric_data=None):
        """
        Fuses emotions from different modalities into a unified emotional profile.

        Args:
            text_emotions (dict, optional): Emotions from text analysis.
            voice_emotion (tuple, optional): A tuple containing (emotion label, confidence score) from voice analysis.
            facial_emotions (dict, optional): Emotions from facial expression analysis.
            biometric_data (dict, optional): Additional biometric input, if available.

        Returns:
            dict: Unified emotional profile with weighted emotions based on available modalities.
        """
        # Define the emotion categories
        emotion_categories = ['happy', 'sad', 'angry', 'neutral', 'fear', 'surprise', 'disgust']
        
        # Initialize emotion scores
        emotion_scores = {emotion: 0.0 for emotion in emotion_categories}
        total_weight = 0.0

        # Handling Text Emotions (from transcription)
        if isinstance(text_emotions, dict):
            for emotion, score in text_emotions.items():
                if emotion in emotion_scores:
                    emotion_scores[emotion] += score * 0.4  # Weight for text emotions
            total_weight += 0.4

        # Handling Voice Emotions (voice_emotion is expected as a tuple with confidence score)
        if isinstance(voice_emotion, tuple) and voice_emotion[0] in emotion_scores:
            emotion_label, confidence = voice_emotion
            emotion_scores[emotion_label] += confidence * 0.3  # Weight for voice tone
            total_weight += 0.3

        # Handling Facial Emotions
        if isinstance(facial_emotions, dict):
            for emotion, score in facial_emotions.items():
                if emotion in emotion_scores:
                    emotion_scores[emotion] += score * 0.3  # Weight for facial emotions
            total_weight += 0.3

        # Normalize the scores if there was valid input
        if total_weight > 0:
            for emotion in emotion_scores:
                emotion_scores[emotion] /= total_weight
        else:
            # If no valid input, assume a neutral state
            emotion_scores['neutral'] = 1.0

        return emotion_scores

    def get_dominant_emotion(self, fused_emotions):
        """
        Returns the dominant emotion based on fused emotional scores.

        Args:
            fused_emotions (dict): A dictionary of emotions and their scores.

        Returns:
            str: The dominant emotion.
        """
        # Ensure all values are floats
        fused_emotions = {k: float(v) for k, v in fused_emotions.items() if isinstance(v, (int, float))}

        # Get the emotion with the highest score
        dominant_emotion = max(fused_emotions, key=fused_emotions.get)
        return dominant_emotion
