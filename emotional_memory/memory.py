import sqlite3
from datetime import datetime
import logging

class EmotionalMemory:
    def __init__(self):
        # Connect to SQLite database (creates the database file if it doesn't exist)
        self.conn = sqlite3.connect('enem_database.db')
        self.create_table()

    def create_table(self):
        """
        Create the table for storing emotional data if it doesn't exist.
        """
        try:
            with self.conn:
                self.conn.execute('''
                    CREATE TABLE IF NOT EXISTS emotional_history (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT NOT NULL,
                        timestamp TEXT NOT NULL,
                        emotion_profile TEXT NOT NULL
                    )
                ''')
                logging.info("SQLite emotional_history table is ready.")
        except Exception as e:
            logging.error(f"Error creating table: {e}")

    def store_emotion(self, user_id, emotion_profile):
        """
        Stores the user's emotion profile in the database.
        """
        try:
            with self.conn:
                self.conn.execute('''
                    INSERT INTO emotional_history (user_id, timestamp, emotion_profile)
                    VALUES (?, ?, ?)
                ''', (user_id, datetime.utcnow().isoformat(), str(emotion_profile)))
                logging.info(f"Stored emotion profile for user {user_id}")
        except Exception as e:
            logging.error(f"Error storing emotion: {e}")

    def retrieve_emotions(self, user_id, start_time=None, end_time=None):
        """
        Retrieves emotional data for the user between optional start and end times.
        """
        query = 'SELECT * FROM emotional_history WHERE user_id = ?'
        params = [user_id]

        if start_time and end_time:
            query += ' AND timestamp BETWEEN ? AND ?'
            params.extend([start_time.isoformat(), end_time.isoformat()])

        try:
            cursor = self.conn.execute(query, params)
            result = cursor.fetchall()
            return result
        except Exception as e:
            logging.error(f"Error retrieving emotions: {e}")
            return []

    def close(self):
        """
        Closes the SQLite database connection.
        """
        self.conn.close()
