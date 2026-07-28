# User Interface - Flask App
from flask import Flask, render_template
from emotional_memory.memory import EmotionalMemory

app = Flask(__name__)
memory = EmotionalMemory()

@app.route('/')
def dashboard():
    user_id = 'example_user'
    emotions = memory.retrieve_emotions(user_id)
    return render_template('dashboard.html', emotions=emotions)

if __name__ == '__main__':
    app.run(debug=True)
