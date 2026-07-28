import pyaudio
import cv2
import json
import os
import wave

CONFIG_FILE = "device_config.json"

def list_microphones():
    """List all available microphones and return them in a numbered list."""
    print("Initializing PyAudio...", flush=True)
    p = pyaudio.PyAudio()
    print("Available Microphones:")
    devices = []
    for i in range(p.get_device_count()):
        device_info = p.get_device_info_by_index(i)
        if device_info["maxInputChannels"] > 0:  # Only list input devices
            devices.append((i, device_info["name"]))
            print(f"{len(devices)}. {device_info['name']}")
    p.terminate()
    return devices

def list_cameras():
    """List available cameras by trying to access them."""
    print("\nDetecting cameras, please be patient...", flush=True)
    cameras = []
    for i in range(10):  # Arbitrary check for first 10 devices
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            cameras.append(i)
            print(f"{len(cameras)}. Camera {i}")
            cap.release()
    return cameras

def select_device(device_list, device_type):
    """Prompt user to select a device from the list."""
    while True:
        try:
            choice = int(input(f"Select a {device_type} by number (or 0 to skip): "))
            if choice == 0:
                return None
            if 1 <= choice <= len(device_list):
                return device_list[choice - 1][0]  # Return the device index
            print("Invalid choice. Please try again.")
        except ValueError:
            print("Invalid input. Please enter a number.")

def test_microphone(device_index):
    """Test the selected microphone by recording and playing back audio."""
    p = pyaudio.PyAudio()
    print("Testing the microphone by recording 5 seconds of audio...")

    try:
        stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, input_device_index=device_index, frames_per_buffer=1024)
        frames = []
        for _ in range(0, int(16000 / 1024 * 5)):  # Record for 5 seconds
            data = stream.read(1024)
            frames.append(data)
        stream.stop_stream()
        stream.close()

        # Save recorded audio as a .wav file
        file_name = "test_microphone.wav"
        wf = wave.open(file_name, 'wb')
        wf.setnchannels(1)
        wf.setsampwidth(p.get_sample_size(pyaudio.paInt16))
        wf.setframerate(16000)
        wf.writeframes(b''.join(frames))
        wf.close()

        # Play back the audio
        print("Playing back the recorded audio...")
        os.system(f'start {file_name}')  # For Windows (replace with 'afplay' on Mac, or 'aplay' on Linux)

        # Ask the user if the recording was clear
        while True:
            user_input = input("Was the recording clear? (y/n): ").lower()
            if user_input == 'y':
                return True
            elif user_input == 'n':
                return False
            else:
                print("Invalid input. Please enter 'y' or 'n'.")

    except Exception as e:
        print(f"Microphone test failed: {e}")
        return False
    finally:
        p.terminate()

def test_camera(camera_index):
    """Test the selected camera by capturing an image and displaying it."""
    print("Testing the camera by capturing an image...")
    cap = cv2.VideoCapture(camera_index)
    if cap.isOpened():
        ret, frame = cap.read()
        cap.release()
        if ret:
            file_name = "test_camera.jpg"
            cv2.imwrite(file_name, frame)
            img = cv2.imread(file_name)
            cv2.imshow("Captured Image", img)
            cv2.waitKey(0)
            cv2.destroyAllWindows()

            # Ask the user if the image is correct
            while True:
                user_input = input("Is the captured image correct? (y/n): ").lower()
                if user_input == 'y':
                    return True
                elif user_input == 'n':
                    return False
                else:
                    print("Invalid input. Please enter 'y' or 'n'.")
    print("Camera test failed!")
    return False

def save_config(config):
    """Save the configuration to a JSON file."""
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f)
    print(f"Configuration saved to {CONFIG_FILE}")

def run_wizard():
    """Run the startup wizard to select and test devices."""
    print("Running Startup Wizard...", flush=True)
    
    # List and select microphone
    while True:
        print("Listing microphones...", flush=True)
        microphones = list_microphones()
        mic_index = select_device(microphones, "microphone")
        if mic_index is not None and test_microphone(mic_index):
            break
        else:
            print("Please select a different microphone.")

    # List and select camera
    while True:
        cameras = list_cameras()
        cam_index = select_device([(i, f"Camera {i}") for i in cameras], "camera")
        if cam_index is not None and test_camera(cam_index):
            break
        else:
            print("Please select a different camera.")

    # Save the configuration
    config = {"microphone": mic_index, "camera": cam_index}
    save_config(config)
    return config

def load_config():
    """Load the configuration from the config file."""
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            config = json.load(f)
            print(f"Loaded configuration: {config}")
            return config
    return None
